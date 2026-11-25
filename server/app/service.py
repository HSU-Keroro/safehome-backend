import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta

from .ai import AIClient
from .devices import DeviceReport, OfflineDriver, SimulatedDriver, unsuccessful
from .errors import DomainError, not_found
from .events import EventBus
from .schemas import (ALLOW, DEVICE_POLICY, GOALS, INSPECTION_DEVICES, ROUTINE_ACTIONS, ROUTINE_POLICIES, STATE_FIELDS, TERMINAL,
                      DeviceResult, Intent, InterpretContext, InterpretInput)
from .overview import is_overview, describe_results, routine_request
from .storage import Store, identifier, iso, public_result, utcnow

logger = logging.getLogger(__name__)
NAMES = {device: spec["label"] for device, spec in DEVICE_POLICY.items()}
ACTION_NAMES = {"turn_on": "켜기", "turn_off": "끄기", "close": "닫기", "lock": "잠그기", "open": "열기",
                "start": "청소 시작", "pause": "일시정지", "stop": "현재 위치 정지", "return_to_base": "충전대 복귀"}
GOOD = {"observed", "applied", "already_satisfied"}


class Service:
    def __init__(self, settings, ai=None, driver=None):
        self.settings = settings
        self.store = Store(settings.database_path)
        self.events = EventBus()
        self.ai = ai or AIClient(settings)
        if driver is not None:
            self.driver = driver
        elif settings.device_mode == "simulated":
            self.driver = SimulatedDriver()
        elif settings.device_mode == "virtual_home":
            from .virtual_home import VirtualHomeDriver
            self.driver = VirtualHomeDriver(settings)
        elif settings.device_mode == "mqtt":
            from .mqtt import MQTTDriver
            self.driver = MQTTDriver(settings)
        else:
            self.driver = OfflineDriver()
        self.lock = asyncio.Lock()
        self.tasks = set()

    async def start(self):
        # Do not replay commands or accept a pre-restart confirmation.
        for record in self.store.all_active():
            self._finish(record, "failed", "서버가 재시작되어 처리 결과를 확인할 수 없어요. 다시 요청해 주세요.",
                         {"code": "SERVER_RESTARTED", "message": "미완료 요청을 자동 재실행하지 않았습니다."})
        for device in self.store.devices():
            device["online"] = False
            self.store.save_device(device)
        await self.driver.start(self.report, self.disconnected)
        self.expirer = asyncio.create_task(self._expiry_loop())

    async def close(self):
        self.expirer.cancel()
        await asyncio.gather(self.expirer, return_exceptions=True)
        for task in tuple(self.tasks):
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.driver.close()
        for record in self.store.all_active():
            self._finish(record, "failed", "서버가 종료되어 요청을 중단했어요.",
                         {"code": "SERVER_STOPPED", "message": "다시 요청해 주세요."})
        await self.ai.close()
        self.store.close()

    def launch(self, record, approved=False):
        task = asyncio.create_task(self._process(record["request_id"], approved))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _emit(self, record, speak=False):
        self.store.save(record)
        self.events.publish("request.updated", {key: record[key] for key in (
            "request_id", "status", "message", "related_request_id")}, record["scope"])
        if speak:
            self.events.publish("speech.requested", {"utterance_id": identifier("utt"),
                                "request_id": record["request_id"], "text": record["message"]}, record["scope"])

    def _set(self, record, status, message):
        record.update(status=status, message=message)
        self._emit(record)

    def _finish(self, record, status, message, error=None):
        record.update(status=status, message=message, error=error,
                      confirmation_expires_at=None, finished_at=iso())
        self._emit(record, speak=True)

    def _expire(self):
        now = utcnow()
        for record in self.store.all_active():
            if (record["status"] == "awaiting_confirmation" and
                    datetime.fromisoformat(record["confirmation_expires_at"]) <= now):
                self._finish(record, "expired", "확인 시간이 지났습니다. 다시 요청해 주세요.")

    async def _expiry_loop(self):
        while True:
            await asyncio.sleep(min(1, self.settings.confirmation_seconds / 2))
            async with self.lock:
                self._expire()

    def _new(self, scope, body, key=None, fingerprint=None):
        return {"request_id": identifier("req"), "scope": scope, "input": body,
                "status": "accepted", "message": "요청을 접수했어요.",
                "confirmation_expires_at": None, "related_request_id": None,
                "results": [], "error": None, "finished_at": None,
                "routine": None, "plan": None, "confirmation_used": False,
                "claims_devices": False, "idempotency_key": key, "fingerprint": fingerprint}

    def _busy(self, excluding=None):
        return any(r["request_id"] != excluding and r["claims_devices"] and
                   r["status"] in {"accepted", "checking", "executing"}
                   for r in self.store.all_active())

    def _cancel_pending(self, scope, excluding=None):
        for previous in self.store.all_active():
            if (previous["scope"] == scope and previous["request_id"] != excluding and
                    previous["status"] == "awaiting_confirmation"):
                self._finish(previous, "cancelled", "새 요청을 받아 이전 제안을 종료했어요.")

    async def accept(self, body, scope, key=None):
        payload = body.model_dump()
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        async with self.lock:
            self._expire()
            if key:
                old = self.store.by_key(scope, key)
                if old:
                    if old["fingerprint"] != fingerprint:
                        raise DomainError(409, "IDEMPOTENCY_CONFLICT", "같은 중복 방지 키에 다른 요청을 보낼 수 없습니다.")
                    return old["request_id"]
            if body.reply_to_request_id:
                parent = self.store.get(body.reply_to_request_id, scope)
                if parent is None:
                    raise not_found()
                if parent["status"] != "awaiting_confirmation":
                    raise DomainError(409, "REPLY_TARGET_NOT_PENDING", "답할 수 있는 질문이 아닙니다.")
            record = self._new(scope, payload, key, fingerprint)
            if body.input.type != "text":
                if self._busy():
                    raise DomainError(409, "CONTROL_BUSY", "다른 제어 요청을 처리 중입니다.")
                self._cancel_pending(scope)
                record["claims_devices"] = True
            self._emit(record)
            self.launch(record)
            return record["request_id"]

    async def pending(self, scope):
        """복귀한 앱에 같은 세션의 미응답 질문만 복구한다. 제어는 실행하지 않는다."""
        async with self.lock:
            self._expire()
            return [public_result(record) for record in self.store.all_active()
                    if record["scope"] == scope and record["status"] == "awaiting_confirmation"]

    async def result(self, request_id, scope):
        async with self.lock:
            self._expire()
            record = self.store.get(request_id, scope)
            if record is None:
                raise not_found()
            return public_result(record)

    def _confirmation(self, request_id, scope, decision):
        self._expire()
        record = self.store.get(request_id, scope)
        if record is None:
            raise not_found()
        if record["status"] == "expired":
            raise DomainError(409, "CONFIRMATION_EXPIRED", "확인 시간이 지났습니다. 다시 요청해 주세요.")
        if record["status"] != "awaiting_confirmation":
            raise DomainError(409, "REQUEST_NOT_PENDING", "현재 확인 대기 중인 요청이 아닙니다.")
        if decision == "cancel":
            self._finish(record, "cancelled", "요청을 취소했어요.")
        else:
            if self._busy(record["request_id"]):
                raise DomainError(409, "CONTROL_BUSY", "다른 제어 요청을 처리 중입니다.")
            record.update(confirmation_expires_at=None, confirmation_used=True, claims_devices=True)
            self._set(record, "checking", "승인을 접수했어요. 현재 상태를 다시 확인할게요.")
            self.launch(record, approved=True)
        return {"request_id": request_id, "status": record["status"]}

    async def confirm(self, request_id, scope, decision):
        async with self.lock:
            return self._confirmation(request_id, scope, decision)

    async def latest(self, scope, routine=None):
        async with self.lock:
            self._expire()
            record = self.store.latest(scope, routine)
            if record is None:
                raise DomainError(404, "ROUTINE_RESULT_NOT_FOUND", "해당 점검 기록이 없습니다.")
            return {key: record[key] for key in (
                "request_id", "routine", "status", "message", "finished_at", "results")}

    async def report(self, report: DeviceReport):
        async with self.lock:
            previous = self.store.device(report.device_id)
            self.store.save_device({**report.model_dump(), "reported_at": iso()})
            self.events.publish("device.updated", {"device_id": report.device_id})
            if (report.device_id == "gas_sensor" and report.state["alarm"] == "detected" and
                    previous["state"]["alarm"] != "detected"):
                message = "가스 센서에서 경고가 보고됐어요. 현장 상태를 확인해 주세요."
                self.events.publish("alert.raised", {"alert_id": identifier("alert"),
                    "device_id": "gas_sensor", "code": "GAS_DETECTED", "message": message})
                self.events.publish("speech.requested", {"utterance_id": identifier("utt"),
                                    "request_id": None, "text": message})

    async def disconnected(self):
        async with self.lock:
            for device in self.store.devices():
                if device["online"]:
                    device["online"] = False
                    self.store.save_device(device)
                    self.events.publish("device.updated", {"device_id": device["device_id"]})

    async def devices(self):
        async with self.lock:
            snapshots = []
            for device in self.store.devices():
                age = None if device["reported_at"] is None else (
                    utcnow() - datetime.fromisoformat(device["reported_at"])).total_seconds()
                snapshots.append({**device,
                    "online": device["online"] and age is not None and age <= self.settings.online_seconds,
                    "freshness": "unknown" if age is None else (
                        "fresh" if age <= self.settings.freshness_seconds else "stale")})
            return {"devices": snapshots}

    async def _process(self, request_id, approved):
        record = self.store.get(request_id)
        try:
            if approved:
                if record["plan"]["kind"] == "routine_start":
                    await self._routine(record)
                else:
                    await self._approved_control(record)
                return
            source = record["input"]["input"]
            if source["type"] == "routine":
                record["routine"] = source["name"]
                await self._routine(record)
            elif source["type"] == "status" or (source["type"] == "text" and is_overview(source["text"])):
                await self._status_overview(record)
            elif source["type"] == "text" and routine_request(source["text"]):
                # e.g. "자기 전에 정리해 줘": not in the model's training data; same routine as the app button.
                record["routine"] = routine_request(source["text"])
                await self._routine(record)
            elif source["type"] == "device":
                await self._device(record, source["device_id"], source["action"],
                                   direct=self.settings.direct_control)
            else:
                async with self.lock:
                    self._set(record, "interpreting", "요청의 뜻을 확인하고 있어요.")
                    parent_id = record["input"].get("reply_to_request_id")
                    parent = self.store.get(parent_id, record["scope"]) if parent_id else None
                    context = InterpretContext(
                        last_system_message=parent["message"] if parent else None,
                        pending_confirmation=bool(parent and parent["status"] == "awaiting_confirmation"))
                intent = await self.ai.interpret(InterpretInput(
                    request_id=request_id, text=source["text"], context=context))
                # Injected inference implementations must obey the same validation.
                intent = Intent.model_validate(intent.model_dump() if isinstance(intent, Intent) else intent)
                await self._intent(record, intent)
        except DomainError as error:
            async with self.lock:
                self._finish(record, "failed", error.message, error.payload())
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Request processing failed: %s", request_id)
            async with self.lock:
                self._finish(record, "failed", "요청 처리 중 오류가 발생했어요.",
                             {"code": "INTERNAL_ERROR", "message": "요청을 처리할 수 없습니다."})

    async def _claim(self, record):
        async with self.lock:
            if self._busy(record["request_id"]):
                raise DomainError(409, "CONTROL_BUSY", "다른 제어 요청을 처리 중입니다.")
            self._cancel_pending(record["scope"], record["request_id"])
            record["claims_devices"] = True
            self._set(record, "checking", "기기 상태를 확인하고 있어요.")

    async def _intent(self, record, intent):
        kind = intent.intent
        if kind == "confirm":
            parent_id = record["input"].get("reply_to_request_id")
            async with self.lock:
                if not parent_id:
                    self._finish(record, "needs_clarification", "어떤 요청에 대한 답인지 다시 말씀해 주세요.")
                    return
                self._confirmation(parent_id, record["scope"], intent.action)
                record["related_request_id"] = parent_id
                message = "승인을 전달했어요. 원래 요청에서 결과를 확인해 주세요." if intent.action == "approve" else "취소를 전달했어요."
                self._finish(record, "succeeded", message)
        elif kind in {"device_control", "device_status", "leave_home", "sleep"}:
            await self._claim(record)
            if kind in {"leave_home", "sleep"}:
                record["routine"] = kind
                # SINGLE_ROUTINE_CONFIRM: skip the 'start the check?' question; the routine still asks
                # once, with the concrete device list, before changing anything.
                if intent.needs_confirm and not self.settings.single_routine_confirm:
                    async with self.lock:
                        self._ask(record, {"kind": "routine_start"},
                                  "외출 전 안전 점검을 해 드릴까요?" if kind == "leave_home" else "취침 전 안전 점검을 해 드릴까요?")
                else:
                    await self._routine(record)
            else:
                device_id = intent.targets[0]
                # The five-field contract cannot identify flame/valve or door/lock observations.
                if kind == "device_status" and device_id in {"gas", "door"}:
                    async with self.lock:
                        self._finish(record, "needs_clarification",
                                     "가스 밸브 위치 또는 도어락 잠금 상태는 앱의 해당 기기 조회 버튼으로 확인해 주세요. 가스불과 문 개폐는 확인할 수 없어요.")
                elif intent.needs_confirm:
                    async with self.lock:
                        actions = [{"device_id": device_id, "action": intent.action}]
                        self._ask(record, {"kind": "control", "actions": actions,
                                          "query_devices": [device_id]}, self._question(actions))
                else:
                    # Reached only when the model did not ask for confirmation (needs_confirm=false).
                    await self._device(record, device_id, "get_state" if kind == "device_status" else intent.action,
                                       direct=self.settings.direct_control)
        elif kind == "routine_result":
            async with self.lock:
                self._cancel_pending(record["scope"], record["request_id"])
            if intent.action is None:
                async with self.lock:
                    self._finish(record, "needs_clarification", "외출·취침 중 어떤 점검의 결과인지 말씀해 주세요.")
                return
            latest = await self.latest(record["scope"], intent.action)
            async with self.lock:
                record.update(related_request_id=latest["request_id"], results=latest["results"])
                self._finish(record, "succeeded", "최근 점검 기록: " + latest["message"])
        else:
            async with self.lock:
                if kind == "out_of_scope":
                    self._finish(record, "rejected", "현재 지원하지 않는 요청이에요.")
                elif kind == "small_talk":
                    self._finish(record, "succeeded", "필요한 기기 제어나 안전 점검을 말씀해 주세요.")
                else:
                    self._finish(record, "needs_clarification", "대상 기기와 원하는 동작을 다시 말씀해 주세요.")

    async def _command(self, record, device_id, action):
        if device_id not in ALLOW or action not in ALLOW[device_id]:
            raise DomainError(422, "INVALID_INPUT", "허용되지 않는 기기 동작입니다.")
        try:
            raw = await asyncio.wait_for(self.driver.execute(record["request_id"], device_id, action),
                                         self.settings.device_timeout)
            result = DeviceResult.model_validate(raw).model_dump()
            if result["device_id"] != device_id:
                raise ValueError("device mismatch")
            if result["status"] in GOOD:
                DeviceReport(device_id=device_id, state=result["state"], online=True, evidence=result["evidence"])
                expected = "observed" if action == "get_state" else "applied"
                value = result["state"][STATE_FIELDS[device_id]]
                if result["status"] != expected or result["evidence"] == "unknown" or value == "unknown" or result["error"]:
                    raise ValueError("unverified device result")
                if action != "get_state" and (self._needs_action(result, action)
                        or self._door_blocked(result, {device_id: action})):
                    raise ValueError("goal mismatch")
            return result
        except TimeoutError:
            return unsuccessful(device_id, "DEVICE_TIMEOUT", "기기 응답이 없어요.", "timeout")
        except (TypeError, ValueError):
            return unsuccessful(device_id, "DEVICE_OUTPUT_INVALID", "기기 응답 형식이나 상태가 올바르지 않아요.")

    async def _query(self, record, devices, stop_on_failure=True):
        results = []
        failed = False
        for device_id in devices:
            result = (unsuccessful(device_id, "PREVIOUS_DEVICE_FAILED", "앞선 기기 점검 실패로 조회하지 않았어요.", "not_executed")
                      if failed and stop_on_failure else await self._command(record, device_id, "get_state"))
            results.append(result)
            failed = failed or result["status"] not in GOOD
            async with self.lock:
                record["results"] = results.copy()
                self._emit(record)
        return results

    async def _device(self, record, device_id, action, direct=False):
        await self._claim(record)
        results = await self._query(record, [device_id])
        run_now = False
        async with self.lock:
            if action == "get_state" or results[0]["status"] not in GOOD:
                self._complete_results(record)
            elif device_id == "door" and action == "lock" and results[0]["state"].get("door_open") == "open":
                record["results"][0] = self._manual_door(results[0])
                self._complete_results(record)
            elif not self._needs_action(results[0], action):
                record["results"][0]["status"] = "already_satisfied"
                self._complete_results(record)
            else:
                actions = [{"device_id": device_id, "action": action}]
                plan = {"kind": "control", "actions": actions, "query_devices": [device_id]}
                if direct:
                    # A clear single allowed control runs without a question; the same re-check,
                    # goal verification and result reporting as an approved control still apply.
                    record["plan"] = plan
                    run_now = True
                else:
                    self._ask(record, plan, self._question(actions))
        if run_now:
            await self._approved_control(record)

    async def _status_overview(self, record):
        await self._claim(record)
        await self._query(record, INSPECTION_DEVICES, stop_on_failure=False)
        async with self.lock:
            self._complete_results(record)

    async def _routine(self, record):
        await self._claim(record)
        routine_actions = self.store.home_preferences()["routines"][record["routine"]]
        results = await self._query(record, INSPECTION_DEVICES, stop_on_failure=False)
        async with self.lock:
            if any(r["status"] not in GOOD for r in results):
                self._complete_results(record)
                return
            actions = self._needed(results, routine_actions)
            for result in record["results"]:
                if result["device_id"] in routine_actions and result["device_id"] not in {a["device_id"] for a in actions}:
                    result["status"] = "already_satisfied"
            record["results"] = [self._manual_door(result) if self._door_blocked(result, routine_actions) else result
                                 for result in record["results"]]
            if not actions:
                self._complete_results(record)
            else:
                self._ask(record, {"kind": "control", "actions": actions,
                                   "query_devices": list(INSPECTION_DEVICES), "routine_actions": dict(routine_actions)}, self._question(actions) + (" 현관문은 먼저 직접 닫아 주세요." if any(self._door_blocked(r, routine_actions) for r in results) else ""))

    @staticmethod
    def _needed(results, actions):
        return [{"device_id": r["device_id"], "action": actions[r["device_id"]]} for r in results
                if r["device_id"] in actions and not Service._door_blocked(r, actions)
                and Service._needs_action(r, actions[r["device_id"]])]

    @staticmethod
    def _needs_action(result, action):
        state = result["state"]
        return (state[STATE_FIELDS[result["device_id"]]] != GOALS[action]
                or (result["device_id"] == "gas" and action == "close" and state.get("flame") == "on"))

    @staticmethod
    def _door_blocked(result, actions):
        return (result["device_id"] == "door" and actions.get("door") == "lock"
                and result["state"].get("door_open") == "open")

    @staticmethod
    def _manual_door(result):
        return {**result, "status": "not_executed", "error": {
            "code": "DOOR_OPEN", "message": "현관문이 열려 있어요. 먼저 문을 닫아 주세요."}}

    @staticmethod
    def _question(actions):
        return ", ".join(f"{NAMES[a['device_id']]} {ACTION_NAMES[a['action']]}" for a in actions) + " 작업을 진행할까요?"

    def _ask(self, record, plan, question):
        if record["confirmation_used"]:
            child = self._new(record["scope"], record["input"])
            child.update(routine=record["routine"], results=record["results"].copy(),
                         related_request_id=record["request_id"], claims_devices=True)
            record["related_request_id"] = child["request_id"]
            self._finish(record, "cancelled", "새 확인 질문이 있어요. 연결된 요청에서 확인해 주세요.")
            record = child
        record.update(plan=plan, status="awaiting_confirmation", message=question,
                      confirmation_expires_at=iso(utcnow() + timedelta(seconds=self.settings.confirmation_seconds)))
        self._emit(record, speak=True)

    async def _approved_control(self, record):
        plan = record["plan"]
        await self._claim(record)
        results = await self._query(record, plan["query_devices"], stop_on_failure=not bool(record["routine"]))
        if any(r["status"] not in GOOD for r in results):
            async with self.lock:
                self._complete_results(record)
            return
        targets = plan.get("routine_actions", ROUTINE_POLICIES[record["routine"]]) if record["routine"] else {a["device_id"]: a["action"] for a in plan["actions"]}
        actions = self._needed(results, targets)
        approved = {(a["device_id"], a["action"]) for a in plan["actions"]}
        if any((a["device_id"], a["action"]) not in approved for a in actions):
            async with self.lock:
                self._ask(record, {**plan, "actions": actions}, self._question(actions))
            return
        by_device = {a["device_id"]: a["action"] for a in actions}
        async with self.lock:
            self._set(record, "executing", "승인한 기기 동작을 처리하고 있어요.")
        failed = False
        final = []
        for observed in results:
            device_id = observed["device_id"]
            if self._door_blocked(observed, targets):
                result = self._manual_door(observed)
            elif device_id not in by_device:
                result = {**observed, "status": "already_satisfied" if device_id in targets else "observed"}
            elif failed:
                result = {**observed, "status": "not_executed", "error": {
                    "code": "PREVIOUS_DEVICE_FAILED", "message": "앞선 기기 제어 실패로 실행하지 않았어요."}}
            else:
                result = await self._command(record, device_id, by_device[device_id])
                failed = result["status"] not in GOOD
            final.append(result)
            async with self.lock:
                record["results"] = final.copy()
                self._emit(record)
        async with self.lock:
            self._complete_results(record)

    def _complete_results(self, record):
        good = sum(result["status"] in GOOD for result in record["results"])
        bad = len(record["results"]) - good
        status = "succeeded" if not bad else "partial_success" if good else "failed"
        simulated = any(r["evidence"] == "simulated" for r in record["results"])
        prefix = "시뮬레이터에서 " if simulated else "기기 보고 기준으로 "
        if bad:
            message = prefix + "일부 작업이 실패했거나 결과를 확인하지 못했어요. 기기별 결과를 확인해 주세요."
        else:
            message = prefix + "요청한 상태 조회·동작을 확인했어요. 기기별 결과를 확인해 주세요."
        if record["routine"] or record["input"]["input"]["type"] == "status" or (record["input"]["input"]["type"] == "text" and is_overview(record["input"]["input"]["text"])):
            message += " " + describe_results(record["results"])
        self._finish(record, status, message)
