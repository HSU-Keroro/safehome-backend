/* Shared floor plan and continuous-clearance navigation. No device/network access. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.SafeHomeNavigation=api;})(typeof window==='object'?window:globalThis,function(){'use strict';
const layout={bounds:{minX:-5,maxX:5,minZ:-3.6,maxZ:3.6},radius:.22,dock:[4.30,2.78],
 furniture:[
 {id:'bed',x:-3.35,z:-2.05,w:1.80,d:2.45},
 {id:'nightstand',x:-4.55,z:-2.65,w:.50,d:.55},
 {id:'dresser',x:-4.25,z:-.25,w:1.0,d:.48},
 {id:'bedroom_partition',x:-1.35,z:-2.08,w:.14,d:2.90},
 {id:'kitchen',x:.30,z:-3.05,w:2.55,d:1.0},
 {id:'refrigerator',x:2.15,z:-3.10,w:.76,d:.82},
 {id:'dining_table',x:.25,z:-1.35,w:1.25,d:.80},
 {id:'dining_chair_left',x:-.65,z:-1.35,w:.43,d:.52},
 {id:'dining_chair_right',x:1.15,z:-1.35,w:.43,d:.52},
 {id:'sofa',x:1.10,z:2.55,w:2.70,d:.95},
 {id:'coffee_table',x:1.10,z:1.20,w:1.25,d:.70},
 {id:'tv_console',x:1.20,z:-.20,w:2.35,d:.45},
 {id:'heater',x:-2.50,z:3.22,w:.70,d:.34},
 {id:'shoe_cabinet',x:4.58,z:-1.55,w:.58,d:1.35},
 {id:'purifier',x:3.35,z:.65,r:.24},
 {id:'reading_chair',x:-3.20,z:1.35,w:1.0,d:.92},
 {id:'resident_feet',x:-3.20,z:1.88,w:.55,d:.32},
 {id:'reading_shelf',x:-4.65,z:1.0,w:.46,d:1.35},
 {id:'floor_lamp',x:-4.0,z:2.35,r:.18},
 {id:'entry_plant',x:3.02,z:-2.95,r:.25},
 {id:'charging_station',x:4.30,z:3.30,w:.66,d:.26},
 // Reserve the whole door swing, not only its current leaf position.
 {id:'door_swing',x:4.12,z:-2.91,w:1.38,d:1.38}
 ],
 route:[[4.05,1.95],[4.05,.15],[3.35,-1.85],[1.70,-2.28],[-.1,-2.28],[2.35,-.85],[2.75,.05],[2.55,1.55],[-.40,.55],[-1.85,-.05],[-1.85,-2.70],[-1.85,.35],[-1.60,2.90],[-4.10,.35],[-1.50,1.40],[.10,1.50]]};
function distanceToObstacle(x,z,o){if(o.r!==undefined)return Math.hypot(x-o.x,z-o.z)-o.r;const dx=Math.max(Math.abs(x-o.x)-o.w/2,0),dz=Math.max(Math.abs(z-o.z)-o.d/2,0);return Math.hypot(dx,dz);}
function clearance(x,z){const b=layout.bounds;return Math.min(x-b.minX,b.maxX-x,z-b.minZ,b.maxZ-z,...layout.furniture.map(o=>distanceToObstacle(x,z,o)));}
function free(x,z){return clearance(x,z)>=layout.radius+.025;}
function lineFree(a,b){const n=Math.max(1,Math.ceil(Math.hypot(b[0]-a[0],b[1]-a[1])/.025));for(let i=0;i<=n;i++){const t=i/n;if(!free(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t))return false;}return true;}
const step=.12,b=layout.bounds,nx=Math.floor((b.maxX-b.minX)/step)+1,nz=Math.floor((b.maxZ-b.minZ)/step)+1;
function point(i){return[b.minX+(i%nx)*step,b.minZ+Math.floor(i/nx)*step];}
const valid=new Uint8Array(nx*nz);for(let i=0;i<valid.length;i++){const p=point(i);valid[i]=free(...p)?1:0;}
function nearest(p){let best=-1,dist=Infinity;for(let i=0;i<valid.length;i++)if(valid[i]){const q=point(i),d=(q[0]-p[0])**2+(q[1]-p[1])**2;if(d<dist&&lineFree(p,q)){dist=d;best=i;}}return best;}
function path(start,goal){if(!free(...start)||!free(...goal))return[];if(lineFree(start,goal))return[goal.slice()];const s=nearest(start),g=nearest(goal);if(s<0||g<0)return[];
 const cost=new Float64Array(valid.length);cost.fill(Infinity);cost[s]=0;const from=new Int32Array(valid.length);from.fill(-1);const open=[s],closed=new Uint8Array(valid.length);const heuristic=i=>{const p=point(i);return Math.hypot(p[0]-goal[0],p[1]-goal[1]);};
 while(open.length){let at=0;for(let k=1;k<open.length;k++)if(cost[open[k]]+heuristic(open[k])<cost[open[at]]+heuristic(open[at]))at=k;const cur=open.splice(at,1)[0];if(closed[cur])continue;if(cur===g){const result=[goal.slice()];let j=g;while(j!==s){result.push(point(j));j=from[j];if(j<0)return[];}result.push(point(s));result.reverse();const smooth=[];let last=start;for(let j=0;j<result.length;){let k=j;while(k+1<result.length&&lineFree(last,result[k+1]))k++;smooth.push(result[k]);last=result[k];j=k+1;}return smooth;}
 closed[cur]=1;const x=cur%nx,z=Math.floor(cur/nx);for(const [dx,dz] of [[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]]){const X=x+dx,Z=z+dz;if(X<0||X>=nx||Z<0||Z>=nz)continue;const next=Z*nx+X;if(!valid[next]||closed[next])continue;if(dx&&dz&&(!valid[z*nx+X]||!valid[Z*nx+x]))continue;const cand=cost[cur]+Math.hypot(dx,dz)*step;if(cand>=cost[next])continue;if(!lineFree(point(cur),point(next)))continue;cost[next]=cand;from[next]=cur;open.push(next);}}
 return[];}
class Robot{
 constructor(start=layout.dock){this.position=free(...start)?start.slice():layout.dock.slice();this.mode='docked';this.waypoint=0;this.path=[];this.heading=0;this.blocked=0;this.distance=0;}
 plan(goal){this.path=path(this.position,goal);return this.path.length>0;}
 tick(mode,dt){dt=Math.max(0,Math.min(.05,dt));if(mode!==this.mode){const before=this.mode;this.mode=mode;if(mode==='returning'||mode==='docked'){this.path=[];if(!this.atDock())this.plan(layout.dock);}else if(mode==='cleaning'&&before!=='paused'){this.path=[];}}
 if(['off','stopped','paused'].includes(mode))return this.position;
 if(mode==='cleaning'&&!this.path.length){let attempts=0;while(attempts++<layout.route.length){const goal=layout.route[this.waypoint++%layout.route.length];if(Math.hypot(goal[0]-this.position[0],goal[1]-this.position[1])>.15&&this.plan(goal))break;}}
 if((mode==='returning'||mode==='docked')&&!this.atDock()&&!this.path.length)this.plan(layout.dock);
 if(!this.path.length)return this.position;const goal=this.path[0],dx=goal[0]-this.position[0],dz=goal[1]-this.position[1],dist=Math.hypot(dx,dz),move=Math.min(dist,dt*(mode==='cleaning'?.46:.85));if(dist<.001){this.path.shift();return this.position;}const next=[this.position[0]+dx/dist*move,this.position[1]+dz/dist*move];
 if(lineFree(this.position,next)){this.position=next;this.heading=Math.atan2(dx,dz);this.distance+=move;if(move>=dist-.00001)this.path.shift();}else{this.blocked++;this.path=[];}return this.position;}
 atDock(){return Math.hypot(this.position[0]-layout.dock[0],this.position[1]-layout.dock[1])<.035;}
}
return{layout,free,lineFree,path,clearance,Robot};});
