/* Local architectural cutaway. Geometry, state effects and navigation are independent of AI. */
(()=>{'use strict';
const canvas=document.getElementById('room'),gl=canvas.getContext('webgl',{antialias:true,alpha:false,preserveDrawingBuffer:true});
if(!gl){document.getElementById('scene-error').textContent='이 브라우저에서 3D 화면을 열 수 없습니다.';return;}
const Nav=window.SafeHomeNavigation,L=Nav.layout;
const vertex=`attribute vec3 aPosition;attribute vec3 aNormal;uniform mat4 uViewProjection,uModel,uSunMatrix;uniform vec3 uScale;varying vec3 vNormal,vWorld;varying vec4 vShadow;void main(){vec4 p=uModel*vec4(aPosition,1.);vWorld=p.xyz;vNormal=normalize(mat3(uModel)*(aNormal/(uScale*uScale)));vShadow=uSunMatrix*p;gl_Position=uViewProjection*p;}`;
const fragment=`precision highp float;varying vec3 vNormal,vWorld;varying vec4 vShadow;uniform vec4 uColor;uniform float uEmission,uMaterial,uLamp,uHasShadow;uniform sampler2D uShadow;
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float depth(vec4 e){return dot(e,vec4(1.,1./255.,1./65025.,1./16581375.));}
float shadow(){if(uHasShadow<.5)return 1.;vec3 p=vShadow.xyz/vShadow.w*.5+.5;if(p.x<0.||p.x>1.||p.y<0.||p.y>1.)return 1.;float s=0.;for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++){float d=depth(texture2D(uShadow,p.xy+vec2(float(x),float(y))*1.7/1024.));s+=(p.z-.0016>d)?0.:1.;}return .55+.45*s/9.;}
void main(){vec3 N=normalize(vNormal),base=uColor.rgb;float grain=0.;
if(uMaterial>0.5&&uMaterial<1.5){float row=floor(vWorld.z/.19);float joint=fract((vWorld.x+mod(row,3.)*.72)/1.82);float edge=min(fract(vWorld.z/.19),1.-fract(vWorld.z/.19));grain=(hash(vec2(row,floor((vWorld.x+mod(row,3.)*.72)/1.82)))-.5)*.055;grain+=sin(vWorld.x*2.+sin(vWorld.z*72.)*.6)*.012;grain-=.10*(1.-smoothstep(0.,.008,edge));grain-=.06*(1.-smoothstep(0.,.002,min(joint,1.-joint)));}
if(uMaterial>1.5&&uMaterial<2.5)grain=sin(vWorld.x*3.+sin(vWorld.z*63.)*.55+sin(vWorld.y*31.)*.15)*.018;
if(uMaterial>2.5&&uMaterial<3.5)grain=(sin(vWorld.x*195.)*sin(vWorld.z*195.)+sin(vWorld.y*170.))*.008;
if(uMaterial>3.5&&uMaterial<4.5){vec2 tile=fract(vWorld.xz/.52);float edge=min(min(tile.x,1.-tile.x),min(tile.y,1.-tile.y));grain=-.09*(1.-smoothstep(0.,.006,edge));}
base+=grain;float sun=max(0.,dot(N,normalize(vec3(-.4,1.,.65))));float hemi=.60+.11*N.y;float sh=shadow();vec3 c=base*(hemi+.30*sun*sh)*(.53+.47*uLamp);vec3 delta=vec3(-4.,1.65,2.35)-vWorld;float lamp=exp(-dot(delta,delta)*.20)*max(0.,dot(N,normalize(delta)));
c+=base*vec3(1.,.74,.43)*(lamp*.80+.045)*uLamp;c+=base*uEmission;gl_FragColor=vec4(clamp(c,0.,1.),uColor.a);}`;
function shader(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
function program(v,f){const p=gl.createProgram();gl.attachShader(p,shader(gl.VERTEX_SHADER,v));gl.attachShader(p,shader(gl.FRAGMENT_SHADER,f));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));return p;}
const mainProgram=program(vertex,fragment),pos=gl.getAttribLocation(mainProgram,'aPosition'),normal=gl.getAttribLocation(mainProgram,'aNormal');
const U={};for(const n of ['uViewProjection','uModel','uScale','uSunMatrix','uColor','uEmission','uMaterial','uLamp','uShadow','uHasShadow'])U[n]=gl.getUniformLocation(mainProgram,n);
function mesh(vertices,normals){const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(vertices),gl.STATIC_DRAW);const n=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,n);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(normals),gl.STATIC_DRAW);return{b,n,count:vertices.length/3}}
function box(){const v=[],n=[];const faces=[[[1,0,0],[.5,-.5,-.5],[.5,.5,-.5],[.5,.5,.5],[.5,-.5,.5]],[[-1,0,0],[-.5,-.5,.5],[-.5,.5,.5],[-.5,.5,-.5],[-.5,-.5,-.5]],[[0,1,0],[-.5,.5,-.5],[-.5,.5,.5],[.5,.5,.5],[.5,.5,-.5]],[[0,-1,0],[-.5,-.5,.5],[-.5,-.5,-.5],[.5,-.5,-.5],[.5,-.5,.5]],[[0,0,1],[.5,-.5,.5],[.5,.5,.5],[-.5,.5,.5],[-.5,-.5,.5]],[[0,0,-1],[-.5,-.5,-.5],[-.5,.5,-.5],[.5,.5,-.5],[.5,-.5,-.5]]];for(const f of faces)for(const i of [1,2,3,1,3,4]){v.push(...f[i]);n.push(...f[0])}return mesh(v,n)}
function cylinder(){const v=[],n=[],count=32;for(let i=0;i<count;i++){const a=i/count*Math.PI*2,b=(i+1)/count*Math.PI*2,x=Math.cos(a)*.5,z=Math.sin(a)*.5,X=Math.cos(b)*.5,Z=Math.sin(b)*.5;v.push(x,-.5,z,x,.5,z,X,.5,Z,x,-.5,z,X,.5,Z,X,-.5,Z);n.push(x*2,0,z*2,x*2,0,z*2,X*2,0,Z*2,x*2,0,z*2,X*2,0,Z*2,X*2,0,Z*2);v.push(0,.5,0,x,.5,z,X,.5,Z,0,-.5,0,X,-.5,Z,x,-.5,z);n.push(0,1,0,0,1,0,0,1,0,0,-1,0,0,-1,0,0,-1,0)}return mesh(v,n)}
function sphere(){const v=[],n=[];function p(a,b){return[Math.sin(a)*Math.cos(b)*.5,Math.cos(a)*.5,Math.sin(a)*Math.sin(b)*.5]}for(let j=0;j<14;j++)for(let i=0;i<24;i++){const a=j/14*Math.PI,b=i/24*Math.PI*2,c=(j+1)/14*Math.PI,d=(i+1)/24*Math.PI*2;for(const q of [p(a,b),p(c,b),p(c,d),p(a,b),p(c,d),p(a,d)]){v.push(...q);n.push(...q.map(x=>x*2))}}return mesh(v,n)}
function lightCone(){const v=[],n=[];for(let i=0;i<40;i++){const a=i/40*Math.PI*2,b=(i+1)/40*Math.PI*2;v.push(Math.cos(a)*.5,-.5,Math.sin(a)*.5,Math.cos(b)*.5,-.5,Math.sin(b)*.5,Math.cos(a)*.10,.5,Math.sin(a)*.10,Math.cos(b)*.5,-.5,Math.sin(b)*.5,Math.cos(b)*.10,.5,Math.sin(b)*.10,Math.cos(a)*.10,.5,Math.sin(a)*.10);for(let j=0;j<6;j++)n.push(0,1,0)}return mesh(v,n)}
const shapes={box:box(),cylinder:cylinder(),sphere:sphere(),cone:lightCone()};
function mul(a,b){const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++)for(let k=0;k<4;k++)o[c*4+r]+=a[k*4+r]*b[c*4+k];return o}
function model(x,y,z,sx,sy,sz,r=0,rz=0){const c=Math.cos(r),s=Math.sin(r),cz=Math.cos(rz),szn=Math.sin(rz);return new Float32Array([c*cz*sx,szn*sx,-s*cz*sx,0,-c*szn*sy,cz*sy,s*szn*sy,0,s*sz,0,c*sz,0,x,y,z,1])}
function norm(a){const l=Math.hypot(...a);return a.map(x=>x/l)}function cross(a,b){return[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]}function dot(a,b){return a.reduce((s,x,i)=>s+x*b[i],0)}
function look(eye,target){const z=norm(eye.map((x,i)=>x-target[i])),x=norm(cross([0,1,0],z)),y=cross(z,x);return new Float32Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1])}
function ortho(w,h){return new Float32Array([1/w,0,0,0,0,1/h,0,0,0,0,-2/60,0,0,0,-1,1])}
function roundBox(){const v=[],n=[],sides=[[0,1,2,1],[0,2,1,-1],[1,2,0,1],[1,0,2,-1],[2,0,1,1],[2,1,0,-1]],steps=6;
 for(const [axis,a,b,sign] of sides)for(let i=0;i<steps;i++)for(let j=0;j<steps;j++){const points=[[i,j],[i+1,j],[i+1,j+1],[i,j],[i+1,j+1],[i,j+1]];for(const [u,w] of points){const p=[0,0,0];p[axis]=sign*.5;p[a]=u/steps-.5;p[b]=w/steps-.5;const c=p.map(x=>Math.max(-.42,Math.min(.42,x))),d=norm(p.map((x,k)=>x-c[k]));v.push(...c.map((x,k)=>x+d[k]*.08));n.push(...d);}}
 return mesh(v,n);}
shapes.round=roundBox();
const objects=[],palette={oak:'#c8ab87',linen:'#d4cec1',ink:'#313735',wall:'#eeeae1',sage:'#879183',white:'#f4f2eb'};
function color(h,a=1){h=palette[h]||h;return[parseInt(h.slice(1,3),16)/255,parseInt(h.slice(3,5),16)/255,parseInt(h.slice(5,7),16)/255,a];}
function add(shape,x,y,z,sx,sy,sz,c,mat=0,r=0){const o={shape,x,y,z,sx,sy,sz,c,mat,r,em:0};objects.push(o);return o;}
const B=(...a)=>add('box',...a),C=(...a)=>add('cylinder',...a),S=(...a)=>add('sphere',...a),R=(...a)=>add('round',...a);
const furniture=id=>L.furniture.find(o=>o.id===id);
function feet(x,z,w,d,h=.16,c='#655849'){for(const X of [-1,1])for(const Z of [-1,1])B(x+X*(w/2-.08),.05+h/2,z+Z*(d/2-.08),.045,h,.045,c);}
function plant(x,z,size=.8,y=.05){C(x,y+.16*size,z,.38*size,.32*size,.38*size,'#b6afa0');C(x,y+.38*size,z,.022,.46*size,.022,'#6d795b');for(let i=0;i<8;i++){const a=i*2.399;S(x+Math.cos(a)*.14*size,y+(.48+(i%3)*.12)*size,z+Math.sin(a)*.14*size,.30*size,.085*size,.16*size,i%2?'#7c896b':'#637459',0,a);}}
// The floor is one continuous wood surface; entry tiles identify a separate circulation zone.
B(0,-.16,0,10.35,.30,7.55,'#bdb3a3');B(0,.005,0,10,.08,7.2,'#ceb895',1);
B(4.10,.052,-2.65,1.80,.018,1.8,'#d1cec5',4);B(4.08,.061,-2.0,1.2,.012,.52,'#92958c',3);
// Exterior cutaway: full-height rear wall, daylight openings along the left side.
B(-.70,1.42,-3.66,8.6,2.84,.13,'wall');B(4.91,1.42,-3.66,.18,2.84,.13,'wall');B(4.14,2.62,-3.66,1.35,.44,.13,'wall');
B(0,.12,-3.55,9.9,.15,.055,'#d6d0c5');
B(-5.05,.39,0,.12,.78,7.2,'wall');B(-5.05,2.70,0,.12,.30,7.2,'wall');
for(const z of [-3.5,-.45,3.46])B(-5.05,1.65,z,.12,1.85,.18,'wall');
for(const [z,length] of [[-2.0,2.8],[1.52,3.55]]){B(-5.01,1.68,z,.035,1.79,length,'#dce5e4');for(const Z of [z-length/2,z,z+length/2])B(-4.94,1.68,Z,.07,1.83,.045,'#fbfaf5');for(const y of [.80,2.58])B(-4.93,y,z,.09,.05,length,'#fbfaf5');B(-4.87,.77,z,.32,.07,length,'#e0ddd3');}
const part=furniture('bedroom_partition');B(part.x,.96,part.z,part.w,1.82,part.d,'#e7e2d7');B(part.x,1.89,part.z,.18,.055,part.d+.04,'#f5f1e9');
// Bedroom: human-scale bed, storage, and modest textiles rather than a figurine scene.
const bed=furniture('bed');feet(bed.x,bed.z,bed.w,bed.d,.18);R(bed.x,.27,bed.z,bed.w,.22,bed.d,'oak',2);R(bed.x,.46,bed.z,1.72,.24,2.35,'white',3);R(bed.x,.80,-3.20,1.89,1.35,.11,'#aaa28f',3);
R(bed.x,.63,-1.74,1.74,.13,1.66,'#b8bcb0',3);R(bed.x,.71,-1.05,1.76,.04,.37,'#849183',3);
for(const x of [-3.77,-2.93])R(x,.69,-2.77,.69,.18,.45,'#f0eee6',3);
const ns=furniture('nightstand');feet(ns.x,ns.z,ns.w,ns.d,.12);B(ns.x,.32,ns.z,ns.w,.40,ns.d,'oak',2);B(ns.x,.37,ns.z+.281,.42,.018,.015,'#aa9377');C(ns.x,.57,ns.z,.15,.065,.15,'#817565');C(ns.x,.73,ns.z,.018,.30,.018,'#817565');C(ns.x,.92,ns.z,.28,.25,.28,'#e7dec9');
const dresser=furniture('dresser');B(dresser.x,.48,dresser.z,dresser.w,.83,dresser.d,'#d0bea2',2);for(const y of [.24,.50,.74]){B(dresser.x,y,dresser.z+.248,.88,.015,.01,'#a18f79');B(dresser.x,y+.06,dresser.z+.265,.14,.018,.02,'#796e5e');}
R(-4.22,.91,-.28,.34,.04,.25,'#b9b5aa');
// Kitchen and refrigerator use the same footprint definitions as collision detection.
const kitchen=furniture('kitchen');B(kitchen.x,.49,kitchen.z,kitchen.w,.88,kitchen.d,'#b5b9af');B(kitchen.x,.98,kitchen.z,kitchen.w+.05,.08,kitchen.d+.02,'#e4e0d5',4);
for(const x of [-.55,.28,1.12]){B(x,.50,-2.54,.78,.77,.02,'#c7c9bf');B(x,.77,-2.51,.30,.018,.026,'#777d74');}
B(.53,1.035,-3.06,1.05,.018,.65,'#3b403d');const burners=[];
for(const x of [.25,.82]){C(x,1.055,-3.06,.33,.022,.33,'#727570');C(x,1.077,-3.06,.19,.02,.19,'#303532');burners.push([x,-3.06]);for(let i=0;i<2;i++)B(x,1.095,-3.06,.39,.018,.025,'#323633',0,i*Math.PI/2);}
B(-.55,1.035,-3.05,.46,.015,.51,'#929b96');B(-.55,1.04,-3.05,.36,.012,.41,'#c8cfcc');C(-.70,1.17,-3.34,.025,.27,.025,'#8a938e');
// Exposed shutoff board at the front edge of the kitchen, above the counter.
C(1.50,1.18,-2.58,.045,.40,.045,'#b79a61');B(1.50,1.33,-2.39,.045,.045,.40,'#b79a61');
R(1.50,1.50,-2.20,.70,.60,.055,'#e6ddc6');B(1.50,1.50,-2.158,.052,.52,.025,'#ac8c50');
const valve=B(1.50,1.50,-2.124,.56,.085,.052,'#b78a68');S(1.50,1.50,-2.085,.15,.15,.055,'#cfb779');
for(const x of [1.20,1.80])for(const y of [1.25,1.75])S(x,y,-2.158,.022,.022,.011,'#9b927a');
const fridge=furniture('refrigerator');R(fridge.x,1.02,fridge.z,fridge.w,1.94,fridge.d,'#e5e5dc');B(fridge.x,.69,-2.677,.69,.012,.012,'#9b9f96');B(2.40,1.34,-2.658,.024,.39,.024,'#b2b6af');B(2.40,.40,-2.658,.024,.34,.024,'#b2b6af');
B(.30,2.10,-3.42,2.20,.52,.37,'#e0dcd1');B(.30,2.38,-3.42,2.25,.035,.39,'#f0ece3');
// A two-place dining area leaves a clear passage to the entrance.
const table=furniture('dining_table');feet(table.x,table.z,table.w,table.d,.72);R(table.x,.80,table.z,table.w,.075,table.d,'#c8b18e',2);
for(const id of ['dining_chair_left','dining_chair_right']){const q=furniture(id);feet(q.x,q.z,q.w,q.d,.43);R(q.x,.51,q.z,q.w,.10,q.d,'#b6b8a7',3);B(q.x+(q.x<table.x?-.17:.17),.77,q.z,.065,.52,.48,'#afb29f',3);}
C(.12,.852,-1.35,.25,.016,.25,'#e5e0d2');C(.45,.90,-1.30,.11,.11,.11,'#f0ece3');
// Living area: low sofa, console and restrained landscape on the television.
B(1.05,.06,1.65,3.6,.018,2.70,'#c9c7bc',3);for(let i=0;i<9;i++)B(-.68+i*.43,.071,1.65,.008,.002,2.62,'#bbbcb1');
const sofa=furniture('sofa');feet(sofa.x,sofa.z,sofa.w,sofa.d,.15,'#675d50');R(sofa.x,.33,sofa.z,sofa.w,.30,sofa.d,'#b0b2a4',3);R(sofa.x,.75,sofa.z+.39,sofa.w,.73,.20,'#a4aa9a',3);
for(const x of [-.13,2.33])R(x,.61,sofa.z,.23,.48,.91,'#a7ad9c',3);
for(const x of [.55,1.65]){R(x,.52,sofa.z-.05,1.04,.15,.68,'#c0c4b5',3);R(x,.80,sofa.z+.23,1.04,.44,.17,'#b3b9a8',3);}
R(-.04,.79,2.42,.38,.37,.16,'#c4b29c',3,.20);R(2.13,.79,2.42,.38,.37,.16,'#9ba89c',3,-.15);
const coffee=furniture('coffee_table');feet(coffee.x,coffee.z,coffee.w,coffee.d,.35);R(coffee.x,.46,coffee.z,coffee.w,.07,coffee.d,'#cfb896',2);B(.86,.51,1.18,.33,.035,.24,'#697769',0,.13);C(1.36,.55,1.25,.10,.10,.10,'#dfd7c5');
const console=furniture('tv_console');feet(console.x,console.z,console.w,console.d,.14);R(console.x,.32,console.z,console.w,.33,console.d,'#c3ac8c',2);for(const x of [.45,1.20,1.95])B(x,.32,.035,.008,.27,.015,'#a79172');
B(1.20,.55,-.20,.54,.035,.24,'#343936');B(1.20,.74,-.20,.075,.37,.075,'#343936');R(1.20,1.15,-.22,1.66,.92,.045,'#303532');const tvScreen=B(1.20,1.15,-.189,1.56,.82,.009,'#252e2b');
const tvArt=[B(1.20,1.26,-.181,1.53,.54,.005,'#b6c6c4'),B(1.20,.91,-.177,1.53,.19,.005,'#82978b'),S(1.63,1.37,-.173,.16,.16,.005,'#d7c9a1')];
// Reading nook for the resident.
const chair=furniture('reading_chair');feet(chair.x,chair.z,chair.w,chair.d,.17);R(chair.x,.38,chair.z,chair.w,.30,chair.d,'#b9ae9e',3);R(chair.x,.81,chair.z-.34,chair.w,.65,.20,'#b0a390',3);for(const x of [-3.66,-2.74])R(x,.61,chair.z,.16,.44,.85,'#b5aa99',3);R(chair.x,.57,chair.z+.07,.67,.13,.68,'#d1c8b9',3);
const shelf=furniture('reading_shelf');B(shelf.x,.72,shelf.z,shelf.w,1.35,shelf.d,'#b6a083',2);for(const y of [.23,.65,1.07])B(-4.399,y,1,.012,.34,1.18,'#e4ddd0');for(let i=0;i<11;i++)B(-4.38,.35, .50+i*.09,.04,.21+(i%3)*.04,.055,['#657566','#8c9184','#c9bda5'][i%3]);
const lamp=furniture('floor_lamp');C(lamp.x,.08,lamp.z,.34,.055,.34,'#555b50');C(lamp.x,.91,lamp.z,.025,1.66,.025,'#6c7165');const lampShade=C(lamp.x,1.77,lamp.z,.53,.39,.53,'#ded5c0');const lampBulb=S(lamp.x,1.59,lamp.z,.12,.08,.12,'#eee7d6');
// A seated older resident with silver hair, a low bun and thin glasses.
// Scenery only: no health, presence, or activity is inferred from this character.
function seatedResident(x,z){
 const skin='#dcb497',hair='#c2c4bd',cardigan='#91838c',trousers='#66716d';
 function limb(a,b,width,c){const dx=b[0]-a[0],dy=b[1]-a[1],dz=b[2]-a[2],length=Math.hypot(dx,dy,dz);const o=C(x+(a[0]+b[0])/2,(a[1]+b[1])/2,z+(a[2]+b[2])/2,width,length,width,c,3,Math.atan2(-dz,dx));o.rz=-Math.acos(dy/length);return o;}
 R(x,.66,z+.05,.47,.20,.47,trousers,3);
 for(const side of [-1,1]){const dx=side*.12;limb([dx,.66,.03],[dx,.57,.35],.18,trousers);S(x+dx,.56,z+.35,.20,.18,.20,trousers,3);limb([dx,.49,.38],[dx,.18,.40],.105,'#b2b5ab');R(x+dx,.13,z+.51,.16,.13,.27,'#5d5a51');}
 R(x,.99,z-.005,.47,.55,.33,cardigan,3);R(x,1.035,z+.171,.21,.38,.023,'#e6dfcf',3);for(const y of [.88,.97,1.06])S(x,y,z+.192,.020,.020,.015,'#c8bdad');
 C(x,1.29,z-.01,.12,.16,.12,skin);
 S(x,1.44,z-.026,.35,.39,.33,hair);S(x,1.365,z-.196,.17,.16,.15,'#b5b9b1');S(x,1.425,z+.09,.28,.32,.205,skin);
 for(const side of [-1,1]){S(x+side*.135,1.43,z+.063,.055,.085,.055,skin);S(x+side*.075,1.57,z+.035,.19,.12,.21,hair);}
 S(x,1.409,z+.203,.045,.061,.045,'#d2a88a');
 for(const side of [-1,1]){const xx=x+side*.066;for(const y of [1.488,1.437])B(xx,y,z+.191,.104,.007,.010,'#756c60');for(const dx of [-.049,.049])B(xx+dx,1.462,z+.191,.007,.057,.010,'#756c60');S(xx,1.462,z+.191,.012,.014,.007,'#484a43');S(x+side*.09,1.399,z+.179,.037,.019,.012,'#cea58c');}
 B(x,1.466,z+.194,.027,.007,.010,'#756c60');R(x,1.366,z+.191,.043,.007,.009,'#a57568');
 // A book on the lap keeps the hands and sitting pose grounded.
 R(x,.792,z+.32,.30,.025,.235,'#777f70',0,.08);B(x,.809,z+.32,.266,.009,.207,'#e8e1d0',0,.08);
 for(const side of [-1,1]){limb([side*.205,1.13,.0],[side*.24,.88,.12],.12,cardigan);limb([side*.24,.88,.12],[side*.10,.835,.30],.11,cardigan);S(x+side*.08,.827,z+.33,.115,.061,.084,skin);}
}
seatedResident(chair.x,chair.z);
// Appliances retain independent live state.
const air=furniture('purifier');C(air.x,.51,air.z,.44,.85,.44,'#ecece3');C(air.x,.13,air.z,.45,.09,.45,'#bec4ba');for(let i=0;i<6;i++)C(air.x,.29+i*.065,air.z,.445,.009,.445,'#bfc5bc');C(air.x,.96,air.z,.37,.027,.37,'#48534a');const purifierLed=C(air.x,.977,air.z,.29,.009,.29,'#818d81');
const fan=[];for(let i=0;i<4;i++)fan.push(B(air.x,.989,air.z,.25,.006,.025,'#b5c5bc',0,i*Math.PI/4));let fanAngle=0;
const h=furniture('heater');feet(h.x,h.z,h.w,h.d,.10);R(h.x,.42,h.z,h.w,.64,h.d,'#dedfd5');B(h.x,.42,h.z+.18,.59,.44,.012,'#4b514b');const heating=[];for(let i=0;i<6;i++)heating.push(B(h.x-.24+i*.095,.42,h.z+.193,.025,.36,.008,'#6e7369'));for(let i=0;i<6;i++)B(h.x,.25+i*.06,h.z+.205,.59,.014,.014,'#70776b');
R(-3.30,2.36,-3.40,1.26,.31,.27,'#e8e8df');const acVent=B(-3.30,2.24,-3.242,1.12,.035,.04,'#7f8d86');const acLed=B(-2.88,2.40,-3.238,.19,.075,.012,'#6a7874');
const acLouvers=[];for(let i=0;i<5;i++)acLouvers.push(B(-3.3,2.225+i*.015,-3.207,1.06,.009,.055,'#81938e'));
const curtains=[];for(const [z,length] of [[-2,2.8],[1.52,3.55]]){B(-4.77,2.66,z,.06,.04,length+.08,'#c2b9a7');for(const side of [-1,1])for(let i=0;i<10;i++)curtains.push({i,side,z,length,obj:B(-4.79+(i%2)*.025,1.66,z+side*(length/2-.07),.055,1.84,.03,i%2?'#d0cbbc':'#ded8cb',3)});}
// Physical door and latch are separate from the lock state.
const hinge=[3.49,-3.54];B(3.46,1.20,-3.56,.08,2.4,.16,'#c1b198',2);B(4.80,1.20,-3.56,.08,2.4,.16,'#c1b198',2);B(4.13,2.40,-3.56,1.42,.09,.16,'#c1b198',2);
const doorBegin=objects.length;B(4.13,1.18,-3.56,1.25,2.30,.11,'#ad9c83',2);B(4.13,1.18,-3.494,1.07,2.12,.02,'#bfae92',2);B(4.59,1.18,-3.47,.15,.31,.03,'#414b43');const lockLed=B(4.59,1.28,-3.448,.05,.018,.008,'#80957c');B(4.48,1.12,-3.43,.25,.035,.045,'#6a7265');const doorParts=objects.slice(doorBegin).map(obj=>({obj,x:obj.x,z:obj.z,r:obj.r}));
const shoe=furniture('shoe_cabinet');R(shoe.x,.59,shoe.z,shoe.w,1.05,shoe.d,'#c5b79f',2);B(4.27,.59,shoe.z,.02,.85,1.17,'#ddd3c1');plant(3.02,-2.95,.75);plant(-4.65,1.1,.50,1.42);
// One framed print, not repeated decorative clutter.
B(-2.92,1.55,-3.50,.58,.76,.045,'#b8ab92');B(-2.92,1.55,-3.47,.49,.67,.015,'#e6e1d5');S(-2.92,1.63,-3.455,.22,.22,.008,'#9caa96');
// Charging station and robot use a clearance-aware planned path, including return to dock.
B(4.30,.18,3.30,.62,.26,.24,'#5b635a');B(4.30,.08,3.15,.64,.05,.38,'#b0b5a9');
const robotBegin=objects.length;C(0,.15,0,.40,.15,.40,'#eeeae0');C(0,.231,0,.35,.015,.35,'#d2d7cd');C(0,.263,0,.075,.05,.075,'#717b6f');const robotLed=B(0,.245,.09,.045,.006,.025,'#8da08b');const robotParts=objects.slice(robotBegin).map(obj=>({obj,x:obj.x,z:obj.z}));
let start=L.dock;try{const p=JSON.parse(sessionStorage.getItem('safehome-robot-v9')||'null');if(p&&Nav.free(...p))start=p;}catch(_){}
const robot=new Nav.Robot(start),tagTargets={light:[-4.,2.05,2.35],gas:[1.50,2.13,-2.16],heater:[h.x,.98,h.z],door:[4.12,2.53,-3.48],air_conditioner:[-3.30,2.72,-3.4],tv:[1.20,1.78,-.2],air_purifier:[3.35,1.20,.65],curtain:[-4.76,2.42,1.65],robot_vacuum:[...L.dock]};
const anim={light:0,heat:0,valve:0,door:0,lock:0,ac:0,tv:0,purifier:0,curtain:0};
let saveAt=0,savedMode=null;
function update(dt,now){const state=window.roomState||{devices:{}},d={light:'off',gas:'closed',heater:'off',door:'locked',air_conditioner:'off',tv:'off',air_purifier:'off',curtain:'open',robot_vacuum:'docked',...state.devices};
 const target={light:d.light==='on'?1:0,heat:d.heater==='on'?1:0,valve:d.gas==='closed'?1:0,door:state.door_open==='open'?1:0,lock:d.door==='locked'?1:0,ac:d.air_conditioner==='on'?1:0,tv:d.tv==='on'?1:0,purifier:d.air_purifier==='on'?1:0,curtain:d.curtain==='closed'?1:0};for(const k in anim)anim[k]+=(target[k]-anim[k])*(1-Math.exp(-dt*5));
 lampShade.c=anim.light>.3?'#ffdf9a':'#bcbcad';lampShade.em=anim.light*.30;lampBulb.c=anim.light>.3?'#fff4c9':'#aaa99a';lampBulb.em=anim.light*1.7;valve.rz=(1-anim.valve)*Math.PI/2;valve.c=anim.valve>.5?'#4d8767':'#cb754b';lockLed.c=anim.lock>.5?'#8faf8c':'#c3a06c';lockLed.em=.18;
 const angle=-anim.door*1.45;for(const p of doorParts){const dx=p.x-hinge[0],dz=p.z-hinge[1];p.obj.x=hinge[0]+Math.cos(angle)*dx+Math.sin(angle)*dz;p.obj.z=hinge[1]-Math.sin(angle)*dx+Math.cos(angle)*dz;p.obj.r=p.r+angle;}
 for(const o of heating){o.c=anim.heat>.1?'#f36e24':'#5b635c';o.em=anim.heat*.9;}acLed.c=anim.ac>.2?'#64d8e6':'#53625c';acLed.em=anim.ac*.9;acVent.sy=.018+anim.ac*.075;acVent.c=anim.ac>.2?'#467d88':'#b1b8ad';for(const o of acLouvers){o.z=-3.215+anim.ac*.065;o.c=anim.ac>.2?'#76abb2':'#a9b5ac';}purifierLed.c=anim.purifier>.2?'#68d5ad':'#617365';purifierLed.em=anim.purifier*.85;fanAngle+=dt*anim.purifier*5;for(let i=0;i<fan.length;i++)fan[i].r=fanAngle+i*Math.PI/4;
 tvScreen.c=anim.tv>.1?'#91a7aa':'#252e2b';tvScreen.em=anim.tv*.12;for(const o of tvArt)o.hidden=anim.tv<.1;
 for(const q of curtains){const width=.20+anim.curtain*(q.length/2-.23);q.obj.sz=width/10+.012;q.obj.z=q.z+q.side*(q.length/2-width*(q.i+.5)/10);}
 const [x,z]=state.devices?.robot_vacuum?robot.tick(d.robot_vacuum,dt):robot.position;for(const p of robotParts){p.obj.x=x+Math.cos(robot.heading)*p.x+Math.sin(robot.heading)*p.z;p.obj.z=z-Math.sin(robot.heading)*p.x+Math.cos(robot.heading)*p.z;}
 robotLed.c=d.robot_vacuum==='cleaning'?'#87b4a0':d.robot_vacuum==='returning'?'#bfa66f':'#8d9888';robotLed.em=d.robot_vacuum==='off'?0:.12;tagTargets.robot_vacuum=[x,.50,z];
 canvas.dataset.robotPose=JSON.stringify({x,z,clearance:Nav.clearance(x,z),mode:d.robot_vacuum,atDock:robot.atDock(),blocked:robot.blocked,distance:robot.distance});canvas.dataset.sceneVersion='effects-v10';canvas.dataset.powerSignature=[d.light,d.heater,d.air_conditioner,d.air_purifier,d.gas].join(':');canvas.dataset.effectsReady=Object.keys(target).every(k=>Math.abs(anim[k]-target[k])<.015)?'true':'false';canvas.dataset.deviceEffects=JSON.stringify({light:anim.light,heater:anim.heat,ac:anim.ac,purifier:anim.purifier,gasClosed:anim.valve});
 if(now-saveAt>1000||savedMode!==d.robot_vacuum){try{sessionStorage.setItem('safehome-robot-v9',JSON.stringify([x,z]));}catch(_){}saveAt=now;savedMode=d.robot_vacuum;}
 return d;}
window.addEventListener('pagehide',()=>{try{sessionStorage.setItem('safehome-robot-v9',JSON.stringify(robot.position));}catch(_){}});
// Soft directional shadows make furniture sit on the floor without exaggerated glowing effects.
const shadowProgram=program('attribute vec3 aPosition;uniform mat4 uViewProjection,uModel;void main(){gl_Position=uViewProjection*uModel*vec4(aPosition,1.);}',`precision highp float;vec4 pack(float d){vec4 e=fract(d*vec4(1.,255.,65025.,16581375.));e-=e.yzww*vec4(1./255.,1./255.,1./255.,0.);return e;}void main(){gl_FragColor=pack(gl_FragCoord.z);}`);
const sunMatrix=mul(ortho(8.2,8.2),look([-4,13,9],[0,0,0])),shadowPos=gl.getAttribLocation(shadowProgram,'aPosition'),shadowVP=gl.getUniformLocation(shadowProgram,'uViewProjection'),shadowModel=gl.getUniformLocation(shadowProgram,'uModel');
const shadowTexture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,shadowTexture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1024,1024,0,gl.RGBA,gl.UNSIGNED_BYTE,null);for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,gl.NEAREST);for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
const fb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,shadowTexture,0);const depthBuffer=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,depthBuffer);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,1024,1024);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depthBuffer);const hasShadow=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;gl.bindFramebuffer(gl.FRAMEBUFFER,null);
function bind(m,location,buffer){gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.enableVertexAttribArray(location);gl.vertexAttribPointer(location,3,gl.FLOAT,false,0,0);}
function draw(o,shadow=false){if(o.hidden)return;const m=shapes[o.shape];bind(m,shadow?shadowPos:pos,m.b);gl.uniformMatrix4fv(shadow?shadowModel:U.uModel,false,model(o.x,o.y,o.z,o.sx,o.sy,o.sz,o.r,o.rz||0));if(!shadow){bind(m,normal,m.n);gl.uniform3f(U.uScale,Math.max(o.sx,.0001),Math.max(o.sy,.0001),Math.max(o.sz,.0001));gl.uniform4fv(U.uColor,color(o.c));gl.uniform1f(U.uEmission,o.em||0);gl.uniform1f(U.uMaterial,o.mat||0);}gl.drawArrays(gl.TRIANGLES,0,m.count);}
const overlay=document.createElement('canvas');overlay.id='room-atmosphere';overlay.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none';canvas.after(overlay);const ctx=overlay.getContext('2d');let vp;
function project(p){const q=[...p,1],o=[0,0,0,0];for(let r=0;r<4;r++)for(let c=0;c<4;c++)o[r]+=vp[c*4+r]*q[c];return[(o[0]/o[3]+1)*.5*canvas.clientWidth,(-o[1]/o[3]+1)*.5*canvas.clientHeight];}
function airEffects(now){const scale=Math.min(devicePixelRatio||1,2),w=canvas.clientWidth,h=canvas.clientHeight;if(overlay.width!==Math.round(w*scale)||overlay.height!==Math.round(h*scale)){overlay.width=Math.round(w*scale);overlay.height=Math.round(h*scale);}ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,w,h);
 if(window.roomState?.gas_flame==='on')for(const [x,z] of burners)for(let j=0;j<8;j++){const a=j*Math.PI/4,p=project([x+Math.cos(a)*.10,1.10,z+Math.sin(a)*.10]),q=project([x+Math.cos(a)*.08,1.23+Math.sin(now*.01+j)*.012,z+Math.sin(a)*.08]);ctx.beginPath();ctx.moveTo(...p);ctx.lineTo(...q);ctx.strokeStyle='rgba(74,140,197,.75)';ctx.lineWidth=1.8;ctx.stroke();}

 // Broad moving airflow ribbons are independent of illumination and heating.
 for(const [amount,origin,up] of [[anim.ac,[-3.3,2.23,-3.13],false],[anim.purifier,[air.x,1.0,air.z],true]])if(amount>.04){
  const count=up?3:4;
  for(let j=0;j<count;j++){
   const phase=(now*.00060+j*.23)%1;ctx.beginPath();
   for(let i=0;i<=24;i++){const t=i/24,p=project([origin[0]+(j-(count-1)/2)*(up?.13:.27)+Math.sin(t*7-now*.002+j)*(up?.045:.055),origin[1]+(up?t*.85:-t*.78),origin[2]+(up?Math.sin(t*4+j)*.05:t*1.38)]);i?ctx.lineTo(...p):ctx.moveTo(...p);}
   ctx.strokeStyle=up?`rgba(62,158,123,${amount*.42})`:`rgba(42,134,171,${amount*.48})`;ctx.lineWidth=up?1.8:2.2;ctx.stroke();
   const t=.10+phase*.83,p=project([origin[0]+(j-(count-1)/2)*(up?.13:.27)+Math.sin(t*7-now*.002+j)*(up?.045:.055),origin[1]+(up?t*.85:-t*.78),origin[2]+(up?Math.sin(t*4+j)*.05:t*1.38)]);
   ctx.beginPath();ctx.arc(p[0],p[1],up?2.2:2.6,0,Math.PI*2);ctx.fillStyle=up?`rgba(62,158,123,${amount*.85})`:`rgba(47,145,181,${amount*.85})`;ctx.fill();
  }
 }
 if(anim.purifier>.04)for(let j=0;j<3;j++){const age=(now*.00048+j/3)%1,r=.23+age*.23;ctx.beginPath();for(let i=0;i<=36;i++){const a=i/36*Math.PI*2,p=project([air.x+Math.cos(a)*r,1.02+age*.75,air.z+Math.sin(a)*r]);i?ctx.lineTo(...p):ctx.moveTo(...p);}ctx.strokeStyle=`rgba(49,161,118,${anim.purifier*(1-age)*.65})`;ctx.lineWidth=1.7;ctx.stroke();}
 if(anim.heat>.05)for(let j=0;j<3;j++){ctx.beginPath();for(let i=0;i<=20;i++){const t=i/20,p=project([h.x+(j-1)*.14+Math.sin(t*8-now*.002+j)*.045,.66+t*.62,h.z+.08]);i?ctx.lineTo(...p):ctx.moveTo(...p);}ctx.strokeStyle=`rgba(214,130,51,${anim.heat*.62})`;ctx.lineWidth=1.6;ctx.stroke();}
 // Local labels are on the physical appliance face, not new model/sensor data.
 const display=(text,point,bg,fg)=>{const p=project(point);ctx.font='600 10px -apple-system,BlinkMacSystemFont,sans-serif';const w=ctx.measureText(text).width+12;ctx.fillStyle=bg;ctx.fillRect(p[0]-w/2,p[1]-9,w,16);ctx.fillStyle=fg;ctx.textAlign='center';ctx.fillText(text,p[0],p[1]+3);};
 // Reinforce the exposed handle at its actual projected position: parallel/open vs crosswise/closed.
 const va=(1-anim.valve)*Math.PI/2,va1=project([1.5-Math.cos(va)*.27,1.5-Math.sin(va)*.27,-2.08]),va2=project([1.5+Math.cos(va)*.27,1.5+Math.sin(va)*.27,-2.08]),vc=project([1.5,1.5,-2.075]);
 ctx.lineCap='round';ctx.beginPath();ctx.moveTo(...va1);ctx.lineTo(...va2);ctx.strokeStyle='#736d52';ctx.lineWidth=6;ctx.stroke();ctx.strokeStyle=anim.valve>.5?'#4a9169':'#d17948';ctx.lineWidth=4;ctx.stroke();ctx.beginPath();ctx.arc(vc[0],vc[1],3,0,Math.PI*2);ctx.fillStyle='#e9ce86';ctx.fill();
 display(anim.valve>.5?'닫힘':'열림',[1.5,1.14,-2.16],anim.valve>.5?'#e7efe3':'#fae4ce',anim.valve>.5?'#456a49':'#a6532e');
 if(anim.ac>.05)display('ON',[-2.88,2.40,-3.17],'#d9f2f5','#236b81');
 if(anim.purifier>.05)display('ON',[air.x,1.01,air.z],'#e2f3e9','#2e745a');
}

let yaw=.57,pitch=.94,zoom=6.2,drag=null,last=0,frame=0;const labels={on:'켜짐',off:'꺼짐',open:'열림',closed:'닫힘',locked:'잠김',unlocked:'잠금 해제',cleaning:'청소 중',paused:'일시 정지',stopped:'제자리 정지',returning:'복귀 중',docked:'충전대 대기'};
function tags(d){const placed=[];for(const [key,p] of Object.entries(tagTargets)){const el=document.getElementById('tag-'+key);if(!el)continue;let[x,y]=project(p);if(key==='air_purifier'){x+=62;y-=32;}let text=labels[d[key]]||d[key];if(d[key]==='on'){if(key==='air_conditioner')text='냉방 중';else if(key==='air_purifier')text='공기 순환 중';else if(key==='heater')text='가열 중';}if(key==='robot_vacuum'&&d[key]==='docked'&&!robot.atDock())text='복귀 중';if(key==='door')text+=' · '+(window.roomState?.door_open==='open'?'문 열림':'문 닫힘');el.querySelector('b').textContent=text;
 const w=el.offsetWidth,h=el.offsetHeight;const anchor=[x,y];let best=null;
 for(const [dx,dy] of [[0,0],[0,h+9],[0,-h-9],[-w-9,0],[w+9,0],[-w*.6,h+9],[w*.6,h+9],[-w*.6,-h-9],[w*.6,-h-9],[0,2*h+18],[0,-2*h-18]]){
  const cx=Math.max(w/2+14,Math.min(canvas.clientWidth-w/2-14,anchor[0]+dx)),cy=Math.max(100+h,Math.min(canvas.clientHeight-58,anchor[1]+dy));let overlap=0;
  for(const r of placed){const ox=Math.max(0,(w+r.w)/2+7-Math.abs(cx-r.x)),oy=Math.max(0,(h+r.h)/2+7-Math.abs(cy-h/2-r.y));overlap+=ox*oy;}
  const score=overlap*100+(cx-anchor[0])**2+(cy-anchor[1])**2;if(!best||score<best.score)best={x:cx,y:cy,score};
 }x=best.x;y=best.y;
 placed.push({x,y:y-h/2,w,h});el.style.transform=`translate(${x}px,${y}px) translate(-50%,-100%)`;el.classList.toggle('active',['on','cleaning','returning','locked','closed'].includes(d[key]));}}
function render(now){const dt=Math.min(.05,last?(now-last)/1000:.016);last=now;const d=update(dt,now),scale=Math.min(devicePixelRatio||1,1.7),w=Math.round(canvas.clientWidth*scale),h=Math.round(canvas.clientHeight*scale);if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}gl.enable(gl.DEPTH_TEST);
 if(hasShadow&&frame++%3===0){gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.viewport(0,0,1024,1024);gl.clearColor(1,1,1,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(shadowProgram);gl.disableVertexAttribArray(normal);gl.uniformMatrix4fv(shadowVP,false,sunMatrix);for(const o of objects)draw(o,true);gl.bindFramebuffer(gl.FRAMEBUFFER,null);}
 gl.viewport(0,0,w,h);gl.clearColor(.953,.949,.929,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.useProgram(mainProgram);const eye=[Math.sin(yaw)*17*Math.cos(pitch),17*Math.sin(pitch),Math.cos(yaw)*17*Math.cos(pitch)];const halfHeight=Math.max(zoom,zoom*h/w*1.18);vp=mul(ortho(halfHeight*w/h,halfHeight),look(eye,[0,.60,0]));gl.uniformMatrix4fv(U.uViewProjection,false,vp);gl.uniformMatrix4fv(U.uSunMatrix,false,sunMatrix);gl.uniform1f(U.uLamp,anim.light);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,shadowTexture);gl.uniform1i(U.uShadow,0);gl.uniform1f(U.uHasShadow,hasShadow?1:0);for(const o of objects)draw(o);airEffects(now);tags(d);requestAnimationFrame(render);}
canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);});canvas.addEventListener('pointermove',e=>{if(!drag)return;yaw=Math.max(-.10,Math.min(1.40,yaw+(e.clientX-drag[0])*.004));pitch=Math.max(.56,Math.min(1.30,pitch+(e.clientY-drag[1])*.003));drag=[e.clientX,e.clientY];});for(const e of ['pointerup','pointercancel'])canvas.addEventListener(e,()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(3.7,Math.min(8,zoom+e.deltaY*.003));},{passive:false});document.getElementById('scene-focus').onclick=()=>{const focused=document.body.classList.toggle('scene-focus');document.getElementById('scene-focus').textContent=focused?'조작 패널 보기':'크게 보기';window.scrollTo({top:0,behavior:'instant'});};document.getElementById('camera-reset').onclick=()=>{yaw=.57;pitch=.94;zoom=6.2;};requestAnimationFrame(render);
})();
