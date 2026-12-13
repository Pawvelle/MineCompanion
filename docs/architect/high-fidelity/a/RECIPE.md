# 实验 A 构造程序和两个历史版本

以下是 [实验 A](../WORKBENCH_A.md) 的原始研究材料。独立编写，输入为原版
Workbench 的 Recipe API。未复制上游构造程序，未将 JavaScript 或动态加载能力引入应用。
只供源码审阅。未经重新核对散列、依赖和操作系统隔离，禁止将文本交给宿主解释器。

## A3

`final.mjs`，UTF-8、LF 换行，末尾有换行符。三版源码、NBT 和坐标摘要均见[实验记录](REVIEW.md)。

```js
// Notre-Dame de Paris. Codex A, independent architectural study before the 2019 fire.
// Read-only recipe input. Local X across the facade, +Z toward the apse, +Y upward.
export default function build(api) {
  const size = [72,144,190], C = 35.5, crossing = 100, east = 155
  const S='smooth_sandstone', Q='quartz_block', W='smooth_quartz', O='cut_sandstone'
  const K='sandstone', L='light_gray_concrete', D='gray_concrete', B='black_concrete'
  const V='blue_concrete', A='lapis_block', G='gold_block', P='purple_concrete'
  const M='dark_oak_planks', H='sea_lantern', J='cyan_concrete', R='red_concrete'
  const {floor,round,abs,max,min,sin,cos,sqrt,hypot,atan2,PI} = Math
  const sides=[-1,1], cells=new Map()
  // A local workpiece permits carving without exporting empty edits.
  function dot(x,y,z,id){
    x=round(x); y=round(y); z=round(z)
    if(!(x>=0&&x<size[0]&&y>=0&&y<size[1]&&z>=0&&z<size[2])) {
      throw Error('outside '+[x,y,z,id].join(','))
    }
    const k=(z*144+y)*72+x
    if (id) cells.set(k,id)
    else cells.delete(k)
  }
  function box(x1,y1,z1,x2,y2,z2,id) {
    for(let x=x1;x<=x2;x++) for(let y=y1;y<=y2;y++)
      for(let z=z1;z<=z2;z++) dot(x,y,z,id)
  }
  // Continuous stair-step masonry seam on arbitrary axes.
  function rib(pt,id,samples=80) {
    let old
    for(let n=0;n<=samples;n++){
      const p=pt(n/samples).map(round)
      if(!old) old=p.slice()
      for(let i=0;i<3;i++) while(old[i]!=p[i]){
        old[i]+=Math.sign(p[i]-old[i]); dot(...old,id)
      }
      dot(...p,id)
    }
  }
  // Two circular arcs meet at a point. w is the half-span.
  function height(u,w,rise) {
    const a=(rise*rise-w*w)/(2*w)
    return sqrt(max(0,(a+w)**2-(abs(u)+a)**2))
  }
  function lancet(u,y,w,spring,rise) {
    return abs(u)<=w && y>=0 && y<=spring+height(u,w,rise)
  }
  function vitrage(u,h) {
    if(h%6===0) return D
    if((u+h)%7===0) return P
    return (u+2*h)%5===0?V:A
  }
  // Circular stone ring and two nested webs, backed with coloured glazing.
  function rose(put,diameter) {
    const r=diameter/2, radius=Math.ceil(r)+2
    for(let i=-radius;i<radius;i++) for(let j=-radius;j<=radius;j++) {
      const x=i+.5, d=hypot(x,j), angle=atan2(j,x)
      if(d>r+1.65) continue
      if(d>=r){ put(i,j,-1,d>r+.8?O:W); put(i,j,-2,d>r+.8?Q:S); continue }
      const petal=floor((angle+PI)*12/PI)
      put(i,j,0,(petal+(d>r*.6?1:0))%4===0?P:(petal%3===0?V:A))
      const spokes=d<r*.63?4:8
      const spoke=abs(sin(angle*spokes))*d/spokes
      const stone=spoke<.37 || abs(x)<.6 || abs(d-r*.59)<.27
      put(i,j,-1,d<1.12?G:stone?Q:null)
      if(abs(d-1.55)<.5) { put(i,j,-1,Q); put(i,j,-2,W) }
      if(d<.8) put(i,j,-2,G)
    }
  }
  function finial(x,y,z,h) {
    box(x,y,z,x,y+h,z,Q)
    for(let n=1;n<=h-3;n+=3){
      box(x-1,y+n,z,x+1,y+n,z,S)
      box(x,y+n,z-1,x,y+n,z+1,S)
    }
    dot(x,y+h,z,W)
  }
  // The pavement follows both ambulatory rings. Seams mark primary circulation.
  for(let z=1;z<=189;z++) for(let x=0;x<72;x++) {
    const d=abs(x-C), rad=hypot(x-C,max(0,z-east))
    if (rad>33 && abs(z-crossing)>10) continue
    let id=round(rad)%9===1||z%9===0?S:Q
    if (d<5) id=d===4.5?K:W
    if(d===6.5&&z%9===2 || d===23.5&&z%9===5) id=H
    if(z>108&&z<154&&d<3) id=R
    dot(x,0,z,id)
  }
  // Nave and choir are independent arrays. Ten nave bays include the western two.
  function span(z0,z1) {
    for(let z=max(z0,6);z<=z1;z++){
      const u=(z-z0)/(z1-z0), e=2*abs(u-.5), t=u*(z1-z0)
      const arch=8+height(e,1,1.46)*4.6
      for(const sign of sides) {
        const x=d=>round(C+sign*d), put=(d,y,id)=>dot(x(d),y,z,id)
        // Double arcade and tall clerestory. Leave open passages beneath the galleries.
        for(let y=1;y<=49;y++){
          const offset=abs(t-(z1-z0)/2)
          if(y>=arch && y<=16) {put(10.5,y,y<arch+1?Q:S);put(19.5,y,y<arch+1?Q:S)}
          if(y===16||y===17)for(let d=10.5;d<=19.5;d++)put(d,y,y===16?Q:S)
          if(y>=18&&y<=28&&!lancet(abs(offset)-2.1,y-18,1.5,6,3)) put(10.5,y,y===27?W:S)
          if(y>28){
            const voided=lancet(offset,y-31,3.35,10,5)
            put(10.5,y,voided ? (offset<.72||y===41?Q:vitrage(round(t),y)) : y===30||y>=48?Q:S)
          }
          if(y>=18&&y<=32)put(19.5,y,lancet(offset,y-20,3,5,4)?(offset<.64?Q:vitrage(round(t),y)):y===31?W:S)
          if(y<=17)put(31.5,y,lancet(offset,y-3,3,7,5)?(offset<.7||y===10?S:vitrage(round(t),y)):y===16?Q:S)
          if(y>=15 && y<=16)for(let d=19.5;d<=31.5;d++)put(d,y,Q)
        }
        // Lower roofs bridge the aisles and chapels.
        for(let d=19.5;d<=31.5;d++) put(d,18+floor((32-d)*.36),d===31.5?Q:L)
        for(let d=10.5;d<=19.5;d++)put(d,32+floor((20-d)*.72),d===19.5?Q:L)
        for(let d=.5;d<=10.5;d++){
          const y=64-round((d-.5)*1.45)
          put(d,y,d===.5?D:L);put(d,y-1,D)
          if((z-z0)===3 && d===6.5) {put(d,y+1,D); put(d,y+2,L)}
          // Stone vault below the timber roof.
          const spring=34+height(d,10.5,15)
          put(d,floor(spring),Q)
        }
      }
    }
  }
  function pier(z){
    for(const sign of sides) {
      const x=d=>round(C+sign*d)
      for(const d of [10.5,19.5]){
        const a=x(d)
        box(a-1,1,z,a+1,16,z,S)
        box(a,1,z-1,a,16,z+1,S)
        for(const y of [1,2,9,16])box(a-1,y,z-1,a+1,y,z+1,y===9?O:Q)
        const top=d===10.5?50:32
        box(a,17,z-1,a,top,z+1,S)
        box(x(d-1),16,z,x(d-1),top-4,z,Q)
        box(x(d+1),16,z,x(d+1),top,z,Q)
        dot(x(d-1),10,z,H)
      }
      // Transverse vault ribs and longitudinal roof seams.
      rib(t=>[C+sign*10.5*t,33+height(10.5*t,10.5,15),z],O)
      rib(t=>[C+sign*(.5+10*t),65-14.5*t,z],D)
      for(const d of [10.5,19.5]) {
        rib(t=>[C+sign*(d+9*t),9+height(abs(9*t-4.5),4.5,6),z],O)
      }
    }
  }
  const nave=Array.from({length:11},(_,n)=>n*9)
  const choir=[110,121,132,143,east]
  for(const stations of [nave,choir]){
    for(let i=1;i<stations.length;i++){
      span(stations[i-1],stations[i])
      if(i%2===0 && i>2) for(const sign of sides) for(const rev of [0,1]){
        const z=stations[i-2]+rev*(stations[i]-stations[i-2])
        rib(t=>[C+sign*10*t,34+height(10*t,10,14),stations[i-1]*(1-t)+z*t],O)
      }
    }
    for(const z of stations) if(z>=9) pier(z)
  }
  // Flying arches land against the outer pier, not on the pitched roof.
  function flyer(cx,cz,dx,dz){
    const at=(d,y,s=0)=>[round(cx+dx*d-dz*s),y,round(cz+dz*d+dx*s)]
    for(let y=1;y<=39;y++){
      const breadth=y<16?1.3:.8
      for(let s=-breadth;s<=breadth+.01;s+=.5)
        for(let d=y<18?30.5:31; d<=(y<21?34:y<31?33.5:33); d+=.5)
          dot(...at(d,y,s),y%8===0?Q:y<28?S:O)
    }
    for(let y=39;y<44;y++) dot(...at(32,y),Q)
    for(const offset of [-.6,0,.6]){
      for(let dt=0;dt<=44;dt++){
        const d=10.5+dt/2
        const y=round(46-16*(1-sqrt(max(0,1-(dt/44)**2))))
        for(let h=0;h<3;h++)dot(...at(d,y+h,offset),h===2?Q:h===0?O:S)
      }
      rib(t=>at(10.5+22*t,46-16*(1-sqrt(max(0,1-t*t))),offset),S)
    }
    rib(t=>at(32+t*2.5,32+t),O)
  }
  for(const sign of sides){
    for(const z of [27,36,45,54,63,72,81]) flyer(C,z,sign,0)
    for(const z of [117,128,139,150]) flyer(C,z,sign,0)
  }
  // Concentric chevet, clerestory and two ambulatory aisles.
  for(let x=1;x<=70;x++) for(let z=east;z<=189;z++){
    const a=x-C,b=z-east,r=hypot(a,b), theta=atan2(b,a)
    const u=theta*6/PI, f=abs(u-floor(u)-.5)
    if(r<11.3){
      const y=round(64-1.45*r)
      for(let k=0;k<3;k++)dot(x,y-k,z,k===0&&f<.04?D:L)
      box(x,round(34+height(r,11,15)),z,x,round(34+height(r,11,15))+2,z,Q)
    }
    if(r>=10&&r<=20) {
      dot(x,16,z,Q)
      dot(x,32+floor((20-r)*.72),z,L)
      dot(x,31+floor((20-r)*.72),z,D)
    }
    if(r>19&&r<32){
      dot(x,15,z,Q)
      dot(x,18+floor((32-r)*.36),z,L)
    }
    for(const [d,h] of [[10.5,49],[19.5,32],[31.5,17]]){
      if(abs(r-d)>.8) continue
      for(let y=1;y<=h;y++){
        if(d<30 && f<.35 && y<=12)continue
        const iswindow= d<15 ? lancet(f*5.5,y-30,1.85,10,4)
            : d<22 ? lancet(f*10,y-19,3.6,6,4) : lancet(abs(f*15-3.6),y-3,2.5,6,4)
        dot(x,y,z,iswindow?vitrage(round(u*10),y):y%8===0||y===h?Q:S)
      }
    }
  }
  for(let i=0;i<6;i++){
    const angle=(i+.5)*PI/6, dx=cos(angle),dz=sin(angle)
    flyer(C,east,dx,dz)
    for(const d of [10,19]){
      const x=round(C+d*dx),z=round(east+d*dz)
      box(x-1,1,z-1,x+1,17,z+1,S)
      box(x,17,z,x,d===10?49:32,z,Q)
    }
    rib(t=>[C+10*t*dx,34+height(t*10,10,14),east+10*t*dz],O)
  }
  // Transept. The north/south roses sit in deep stone frames under the gables.
  for(const sign of sides){
    const x=d=>round(C+sign*d)
    const g=(u,y,s,id)=>dot(x(33.5-s),y,crossing+u,id)
    for(let u=-10;u<=10;u++){
      const top=64-round(abs(u)*1.45)
      for(let y=1;y<=top;y++){
        let id=y===21||y===48||y===50?W:S
        if(lancet(u,y-1,6.5,8,10))id=y<10&&abs(u)<3?null:abs(u)>5.5?O:M
        if(y>50 && abs(u)<6 && y<top-1 && u%2!==0)id=O
        g(u,y,0,id)
        if(y===20||y===47||y===49||y===top)g(u,y,-1,Q)
      }
      for(let d=10.5;d<34;d++){
        dot(x(d),top,crossing+u,L)
        dot(x(d),top-1,crossing+u,D)
        dot(x(d),round(34+height(abs(u),10,15)),crossing+u,Q)
      }
    }
    for(const s of sides){
      const z=crossing+s*10
      for(let d=10.5;d<=34.5;d++)for(let y=1;y<50;y++){
        const passage=d<28&&y<=13&&abs(d-19.5)>1
        if(!passage)dot(x(d),y,z,y%16===0?Q:S)
      }
      box(x(34.5)-1,1,z-1,x(34.5)+1,51,z+1,S)
      finial(x(33.5),51,z,7)
      box(x(31.5),43,z,x(31.5),49,z,Q); finial(x(31.5),49,z,5)
      rib(t=>[x(34.5),50+15*t,crossing+s*10*(1-t)],Q)
    }
    rose((i,j,k,id)=>g(i,34+j,k,id),19.65)
    for(let i=-9;i<=9;i++)for(let y=0;y<20;y++){
      const a=abs(i)
      if(lancet(a,y,8.5,8,12)&&!lancet(a,y,6.6,8,10))g(i,y,-1,Q)
    }
  }
  for(let x=26;x<=45;x++) for(let z=90;z<=110;z++){
    const u=max(abs(x-C),abs(z-crossing))/10
    box(x,round(34+height(u,1,1.5)*10),z,x,round(34+height(u,1,1.5)*10)+4,z,Q)
    const y=64-round(1.4*min(abs(x-C),abs(z-crossing)))
    dot(x,y,z,L); dot(x,y-1,z,D)
  }
  // Octagonal lead base, louvres, taper, copper figures, finial and weathercock.
  for(let y=55;y<=141;y++){
    const r=y<=65?9-(y-55)*.25:y<76?5.7:y<=95?4.5:4.55-(y-96)*.085
    for(let ix=-10;ix<10;ix++)for(let iz=-10;iz<=10;iz++){
      const u=abs(ix+.5), v=abs(iz), d=max(u,v,(u+v)/Math.SQRT2)
      if(d>r+.5)continue
      let id=y===66||y===75||y===92||y===95?D:L
      if(d>r-.81) id=y<75||y===94||y===78||y===89?L:D
      if(y>77&&y<91&&d>r-1&&abs(u-v)>1.5&&min(u,v)>.65)id=B
      if(y>95) id=d>r-.9 && min(u,v)<.61 && d>2?L:D
      dot(36+ix,y,crossing+iz,id)
    }
  }
  for(const s of sides)for(const t of sides){
    for(let n=0;n<4;n++){
      const x=round(C+s*(10.5-1.5*n)), z=crossing+t*(10-n)
      box(x,49,z,x,55+3*n,z,D)
      box(x,56+3*n,z,x,58+3*n,z,J)
    }
    const x=round(C+s*4.5),z=crossing+t*4
    box(x,65,z,x,99,z,D)
    box(x,73,z,x,91,z,L)
  }
  box(35,139,100,36,142,100,D)
  box(34,141,100,37,141,100,G)
  dot(35,143,100,G); dot(36,143,100,G)
  // West front. Recessed voussoirs, three trumeaux and open door passages.
  const portals = [15.5,35.5,55.5]
  for(let x=3;x<=68;x++){
    const center=portals[x<25?0:x<47?1:2], mid=center===C, u=abs(x-center)
    const crown=mid?13.4:11.5
    for(let y=1;y<=67;y++) {
      let id=[23,24,31,32,51,52,65,66].includes(y)?Q:S
      if(y<=23){
        for(let depth=0;depth<5;depth++){
          const outside=9.4-depth*.95
          if(!lancet(u,y-1,outside,8,crown-depth*1.2)) {
            for(let w=depth;w<=4;w++)dot(x,y,1+w,w===depth&&depth? [S,Q,O,W,S][depth]:id)
            break
          }
          if(depth===4){
            const lintel=y>=10
            const pattern=(x+y)%4===0
            if(lintel || u<=.5 || u>=4.5) dot(x,y,5,lintel?pattern?K:O:u<=.5?Q:M)
          }
        }
      } else if(y>=53 && y<=64){
        const bar=(x-4)%2===0
        if(bar||y===64||y===53) {
          dot(x,y,2,y===54||y===63?W:Q)
          dot(x,y,3,S)
        }
        if(y>=61&&y<=64&&((x+y)%4===1||y===64)) { dot(x,y,2,S); dot(x,y,1,O) }
        if(center!==C)dot(x,y,5,bar?S:O)
      } else {
        dot(x,y,4,id); dot(x,y,5,id)
        if([24,31,32,52,65,66].includes(y)) box(x,y,1,x,y,4,id)
        if(y>=25&&y<=30)dot(x,y,3,O)
      }
    }
    if(x%2===0){ dot(x,33,1,Q); dot(x,67,1,Q) }
  }
  for(let n=0;n<28;n++){
    const x=round(5+61*n/27)
    box(x,25,2,x,30,2,S)
    box(x,26,1,x,29,1,Q)
    dot(x,30,1,O)
  }
  for(const x of [4,24,47,67]){
    box(x-1,1,0,x+1,19,3,S)
    box(x-1,20,1,x+1,51,4,S)
    box(x-1,53,0,x+1,66,3,Q)
    for(const y of [2,10,15,23,24,31,32,45,51,52,63,65,66])box(x-1,y,0,x+1,y,3,Q)
    box(x,12,0,x,14,0,O)
  }
  rose((i,j,k,id)=>dot(36+i,41+j,4+k,id),14.55)
  for(const side of [15.5,55.5]){
    for(let x=round(side)-9;x<=round(side)+8;x++){
      const d=x-side
      for(let y=34;y<=51;y++){
        const u=abs(abs(d)-3.5), ring=hypot(d,y-46.5)
        if(lancet(u,y-34,2.6,6,3.6)){
          dot(x,y,4,A); dot(x,y,3,D)
        } else if(lancet(u,y-34,3.2,6,4.6))dot(x,y,3,Q)
        if(ring<3) dot(x,y,3,ring<1?Q:D)
        if(ring>=2.8&&ring<3.8)dot(x,y,3,W)
        if(lancet(d,y-34,8.9,6,11)&&!lancet(d,y-34,7.8,6,10)){dot(x,y,3,S);dot(x,y,2,O)}
      }
    }
  }
  // Bells are suggested by dark recesses. Four tower faces share a two-arch template.
  for(const sign of sides){
    const x0=round(C+sign*20)
    for(let turn=0;turn<4;turn++){
      const pt=(i,y,depth)=>{
        const a=i+.5,b=depth-10.5
        return [[x0-1-i,y,round(13.5-b)],[round(x0-.5-b),y,13+i+1],
          [x0+i,y,round(13.5+b)],[round(x0-.5+b),y,13-i]][turn]
      }
      for(let i=-11;i<=10;i++){
        const u=abs(abs(i+.5)-4.8)
        for(let y=1;y<=102;y++){
          if(y<=66 && turn===2)continue
          if(y<16 && (turn===0 || turn===1&&sign<0 || turn===3&&sign>0)) continue
          if(y<45 && turn!==0&&turn!==2 && ((sign<0&&turn===3)||(sign>0&&turn===1))) {
            if(y>16 && i>-6&&i<6&&y<39)dot(...pt(i,y,0),i===0||i===-1?S:L)
            else dot(...pt(i,y,0),y%12===0?Q:S)
            continue
          }
          if(y<67){dot(...pt(i,y,0),y%11===0?Q:S);continue}
          const p=y-69
          if(lancet(u,p,3.1,19,6.4)){
            dot(...pt(i,y,2),B)
            if(y%6===0) dot(...pt(i,y,1),D)
          } else {
            dot(...pt(i,y,0),y===68||y===98||y===101?Q:S)
            dot(...pt(i,y,1),S)
            if(lancet(u,p,4.4,19,8)||abs(i)>8)dot(...pt(i,y,-1),Q)
          }
          if(y===67||y===99||y===101)for(let a=-2;a<=1;a++)dot(...pt(i,y,a),Q)
          if(y===102 && i%2===0)dot(...pt(i,y,-1),S)
        }
      }
    }
    box(x0-11,67,3,x0+10,67,24,Q)
    box(x0-11,99,3,x0+10,99,24,L)
    for(const i of [-11,10])for(const z of [3,24]){
      box(x0+i-1,67,z-1,x0+i+1,102,z+1,Q)
      dot(x0+i,103,z,Q)
    }
  }
  // The inner arches of the crossing continue the load paths into four clustered piers.
  for(const side of sides) for(const sg of sides){
    const x=round(C+side*10.5), z=crossing+sg*10
    box(x-1,1,z-1,x+1,49,z+1,Q)
    box(x-2,1,z,x+2,32,z,S);box(x,1,z-2,x,32,z+2,S)
    for(const y of [1,10,16,31,32])box(x-2,y,z-1,x+2,y,z+1,Q)
    rib(t=>[x+(C-x)*t,33+height(10*(1-t),10,15),z+(crossing-z)*t],O)
  }
  // Corner shoulders, pointed screens and paired mullions on the tower flanks.
  for(const sign of sides){
    const x=round(C+sign*30.5),x0=round(C+sign*20)
    for(let i=-9;i<=9;i++){
      const z=i+14, u=abs(i)
      for(let y=3;y<67;y++){
        let id=S
        if(y>=24&&y<=30)id=i%2===0?Q:O
        if(lancet(abs(u-4.5),y-34,3.1,8,6.6))id=abs(u-4.5)<.7?Q:D
        if(y>=53&&y<=63)id=i%2===0?Q:O
        if(y<16&&lancet(abs(u-4.5),y-3,3,7,5))id=abs(u-4.5)<.7?Q:A
        if([16,22,31,32,51,52,65].includes(y))id=Q
        dot(x,y,z,id)
        if(u>=8||[16,31,32,51,65].includes(y))dot(x+sign,y,z,Q)
        if(u>8)dot(x+2*sign,y,z,S)
      }
    }
    for(let dx=-10;dx<=10;dx++){
      if(abs(x0+dx-C)<12)continue
      for(let y=33;y<=66;y++){
        const twin=abs(abs(dx)-4.6)
        const id=lancet(twin,y-36,3.1,6,6)?twin<.65?S:D:y>52&&y<65?dx%2===0?Q:O:S
        dot(x0+dx,y,24,id)
        if(y===51||y===52||y===65)dot(x0+dx,y,25,Q)
      }
    }
    for(const d of [10.5,29.5]){
      const a=round(C+sign*d)
      box(a-1,69,2,a+1,96,2,Q)
      for(let y=70;y<=98;y+=5)dot(a,y,1,S)
    }
    for(const z of [3,24]){
      box(x,2,z-1,x,66,z+1,S)
      box(x+sign,2,z-1,x+sign,66,z+1,Q)
    }
  }
  // Recessed door leaves leave both passages and the centre mullion legible.
  for(const c of portals)for(const sign of sides){
    const x=round(c+3.5*sign)
    box(x,1,5,x,9,6,M)
    for(const y of [2,7])dot(x,y,4,O)
    const jamb=round(c+6.5*sign)
    box(jamb,2,3,jamb,10,5,O);for(let y=3;y<=9;y+=2)dot(jamb,y,2,Q)
  }
  // Brass and stone dots articulate statue heads below the rail.
  for(let i=0;i<28;i++){
    const x=round(5+61*i/27)
    dot(x,29,0,S);dot(x,27,0,O)
  }
  // Transept returns are pierced where the upper galleries terminate.
  for(const side of sides)for(const s of sides){
    const z=crossing+s*10
    for(let n=0;n<2;n++){
      const cx=round(C+side*(16+9*n))
      for(let i=-4;i<=4;i++)for(let y=30;y<=49;y++){
        const id=lancet(i,y-32,3,8,5.7)?i===0||y===40?S:vitrage(i,y):y===48?Q:S
        dot(cx+i,y,z,id)
        if(abs(i)===4)dot(cx+i,y,z+s,Q)
      }
    }
  }
  // Vertical ridges on the lead spire and four offsets around the octagonal lantern.
  for(const side of sides)for(const s of sides){
    const x=round(C+4.5*side)
    for(let y=75;y<=92;y++){
      dot(x,y,crossing+s*4,y===89?L:D)
      dot(x-side,y,crossing+s*4,D)
    }
    for(let y=65;y<=73;y++)dot(x+side,y,crossing+s*3,D)
  }
  // Narrow lancets and crockets of the lead lantern.
  for(const s of sides){
    for(let t=-4;t<=4;t++)for(let y=75;y<=95;y++){
      const u=abs(t)
      if(u>3||u===0||y===75||y===92||y===95) {
        dot(round(C+4.5*s),y,crossing+t,L)
        dot(35+t,y,crossing+4*s,L)
      }
    }
    for(const q of sides){
      const x=round(C+4.5*s),z=crossing+q*4
      box(x,77,z,x,99,z,L)
      box(x+s,79,z,x+s,94,z,D)
      for(const y of [80,85,90,94])dot(x+s,y,z,L)
    }
  }
  // Small openings around the ridge and the choir landing.
  for(const side of sides){
    for(const z of [119,128,137,146]){
      const x=round(C+side*5.5)
      box(x,1,z,x,2,z+3,M)
      box(x+side,1,z,x+side,2,z+3,M)
      box(x+side,3,z,x+side,3,z+3,O)
    }
    for(let i=0;i<7;i++){
      const x=round(C+side*(2.5+i))
      for(let z=24;z<84;z+=5){
        dot(x,1,z,M)
        dot(x,2,z,M)
      }
    }
    for(const z of [28,46,64,82,119,140]){
      const x=round(C+side*8.5)
      box(x,9,z,x,12,z,O)
      dot(x,8,z,H)
      box(x,12,z,x,12,z+3,O)
      box(x+side,12,z,x+side,12,z+3,S)
      box(x+side*2,12,z,x+side*2,12,z+3,S)
    }
  }
  box(33,1,145,38,2,148,Q)
  box(32,3,144,39,3,149,W)
  box(35,4,148,36,8,148,G)
  box(34,7,148,37,7,148,G)
  const structure=api.createStructure(size)
  for(const [k,block] of cells) {
    api.setBlock(structure,[k%72,floor(k/72)%144,floor(k/10368)],'minecraft:'+block)
  }
  return {structure,metadata:{name:'notre-dame-a'}}
}
```

## A3 → A2

以下均为无上下文的统一差异。依次对上方纯文本应用这两份差异可还原历史版本。
`iteration-2.mjs` 和 `iteration-1.mjs` 均与实际构建输入用字节比对复核。

```diff
--- final.mjs
+++ iteration-2.mjs
@@ -59,3 +59,2 @@
-      const spokes=d<r*.63?4:8
-      const spoke=abs(sin(angle*spokes))*d/spokes
-      const stone=spoke<.37 || abs(x)<.6 || abs(d-r*.59)<.27
+      const spokes=d<r*.57?4:8
+      const stone=abs(sin(angle*spokes))*d/spokes < .28 || abs(d-r*.55)<.25
@@ -63 +62 @@
-      if(abs(d-1.55)<.5) { put(i,j,-1,Q); put(i,j,-2,W) }
+      if(abs(d-1.55)<.4) { put(i,j,-1,Q); put(i,j,-2,W) }
@@ -265,2 +264,2 @@
-      if(d>r-.81) id=y<75||y===94||y===78||y===89?L:D
-      if(y>77&&y<91&&d>r-1&&abs(u-v)>1.5&&min(u,v)>.65)id=B
+      if(d>r-.81) id=y<75||y===94?L:D
+      if(y>77&&y<91&&d>r-1&&abs(u-v)>1.5&&min(u,v)>.65)id=D
@@ -439 +438 @@
-    box(jamb,2,3,jamb,10,5,O);for(let y=3;y<=9;y+=2)dot(jamb,y,2,Q)
+    for(let y=3;y<=9;y+=2)dot(jamb,y,2,Q)
@@ -467,44 +465,0 @@
-  // Narrow lancets and crockets of the lead lantern.
-  for(const s of sides){
-    for(let t=-4;t<=4;t++)for(let y=75;y<=95;y++){
-      const u=abs(t)
-      if(u>3||u===0||y===75||y===92||y===95) {
-        dot(round(C+4.5*s),y,crossing+t,L)
-        dot(35+t,y,crossing+4*s,L)
-      }
-    }
-    for(const q of sides){
-      const x=round(C+4.5*s),z=crossing+q*4
-      box(x,77,z,x,99,z,L)
-      box(x+s,79,z,x+s,94,z,D)
-      for(const y of [80,85,90,94])dot(x+s,y,z,L)
-    }
-  }
-  // Small openings around the ridge and the choir landing.
-  for(const side of sides){
-    for(const z of [119,128,137,146]){
-      const x=round(C+side*5.5)
-      box(x,1,z,x,2,z+3,M)
-      box(x+side,1,z,x+side,2,z+3,M)
-      box(x+side,3,z,x+side,3,z+3,O)
-    }
-    for(let i=0;i<7;i++){
-      const x=round(C+side*(2.5+i))
-      for(let z=24;z<84;z+=5){
-        dot(x,1,z,M)
-        dot(x,2,z,M)
-      }
-    }
-    for(const z of [28,46,64,82,119,140]){
-      const x=round(C+side*8.5)
-      box(x,9,z,x,12,z,O)
-      dot(x,8,z,H)
-      box(x,12,z,x,12,z+3,O)
-      box(x+side,12,z,x+side,12,z+3,S)
-      box(x+side*2,12,z,x+side*2,12,z+3,S)
-    }
-  }
-  box(33,1,145,38,2,148,Q)
-  box(32,3,144,39,3,149,W)
-  box(35,4,148,36,8,148,G)
-  box(34,7,148,37,7,148,G)
```

## A2 → A1

```diff
--- iteration-2.mjs
+++ iteration-1.mjs
@@ -59,2 +59,2 @@
-      const spokes=d<r*.57?4:8
-      const stone=abs(sin(angle*spokes))*d/spokes < .28 || abs(d-r*.55)<.25
+      const spokes=d<r*.57?6:12
+      const stone=abs(sin(angle*spokes))*d/spokes < .33 || abs(d-r*.55)<.36
@@ -62 +62 @@
-      if(abs(d-1.55)<.4) { put(i,j,-1,Q); put(i,j,-2,W) }
+      if(abs(d-1.55)<.4) put(i,j,-2,W)
@@ -86 +86 @@
-    for(let z=max(z0,6);z<=z1;z++){
+    for(let z=z0;z<=z1;z++){
@@ -146 +146 @@
-      if(i%2===0 && i>2) for(const sign of sides) for(const rev of [0,1]){
+      if(i%2===0) for(const sign of sides) for(const rev of [0,1]){
@@ -184 +184 @@
-      box(x,round(34+height(r,11,15)),z,x,round(34+height(r,11,15))+2,z,Q)
+      dot(x,round(34+height(r,11,15)),z,Q)
@@ -242 +242 @@
-      box(x(31.5),43,z,x(31.5),49,z,Q); finial(x(31.5),49,z,5)
+      finial(x(31.5),49,z+s*2,5)
@@ -253 +253 @@
-    box(x,round(34+height(u,1,1.5)*10),z,x,round(34+height(u,1,1.5)*10)+4,z,Q)
+    dot(x,round(34+height(u,1,1.5)*10),z,Q)
@@ -259 +259 @@
-    const r=y<=65?9-(y-55)*.25:y<76?5.7:y<=95?4.5:4.55-(y-96)*.085
+    const r=y<=65?9-(y-55)*.25:y<76?6.3:y<=95?5.3:5.5-(y-96)*.105
@@ -264 +264 @@
-      if(d>r-.81) id=y<75||y===94?L:D
+      if(d>r-.81)id=y%7===0?D:L
@@ -266 +266 @@
-      if(y>95) id=d>r-.9 && min(u,v)<.61 && d>2?L:D
+      if(d>r-.9 && y>95 && y%6===0 && d>2)id=D
@@ -309 +309 @@
-        if(y>=61&&y<=64&&((x+y)%4===1||y===64)) { dot(x,y,2,S); dot(x,y,1,O) }
+        if(y>=61&&y<=64&&((x+y)%4===1||y===64)) dot(x,y,1,O)
@@ -343 +343 @@
-        if(lancet(d,y-34,8.9,6,11)&&!lancet(d,y-34,7.8,6,10)){dot(x,y,3,S);dot(x,y,2,O)}
+        if(lancet(d,y-34,8.9,6,11)&&!lancet(d,y-34,7.8,6,10))dot(x,y,2,O)
@@ -353 +353 @@
-        return [[x0-1-i,y,round(13.5-b)],[round(x0-.5-b),y,13+i+1],
+        return [[x0-1-i-1,y,round(13.5-b)],[round(x0-.5-b),y,13+i+1],
@@ -370 +370 @@
-            if(y%6===0) dot(...pt(i,y,1),D)
+            if(y%4===0) dot(...pt(i,y,1),D)
@@ -386,26 +385,0 @@
-    }
-  }
-  // The inner arches of the crossing continue the load paths into four clustered piers.
-  for(const side of sides) for(const sg of sides){
-    const x=round(C+side*10.5), z=crossing+sg*10
-    box(x-1,1,z-1,x+1,49,z+1,Q)
-    box(x-2,1,z,x+2,32,z,S);box(x,1,z-2,x,32,z+2,S)
-    for(const y of [1,10,16,31,32])box(x-2,y,z-1,x+2,y,z+1,Q)
-    rib(t=>[x+(C-x)*t,33+height(10*(1-t),10,15),z+(crossing-z)*t],O)
-  }
-  // Corner shoulders, pointed screens and paired mullions on the tower flanks.
-  for(const sign of sides){
-    const x=round(C+sign*30.5),x0=round(C+sign*20)
-    for(let i=-9;i<=9;i++){
-      const z=i+14, u=abs(i)
-      for(let y=3;y<67;y++){
-        let id=S
-        if(y>=24&&y<=30)id=i%2===0?Q:O
-        if(lancet(abs(u-4.5),y-34,3.1,8,6.6))id=abs(u-4.5)<.7?Q:D
-        if(y>=53&&y<=63)id=i%2===0?Q:O
-        if(y<16&&lancet(abs(u-4.5),y-3,3,7,5))id=abs(u-4.5)<.7?Q:A
-        if([16,22,31,32,51,52,65].includes(y))id=Q
-        dot(x,y,z,id)
-        if(u>=8||[16,31,32,51,65].includes(y))dot(x+sign,y,z,Q)
-        if(u>8)dot(x+2*sign,y,z,S)
-      }
@@ -413,18 +386,0 @@
-    for(let dx=-10;dx<=10;dx++){
-      if(abs(x0+dx-C)<12)continue
-      for(let y=33;y<=66;y++){
-        const twin=abs(abs(dx)-4.6)
-        const id=lancet(twin,y-36,3.1,6,6)?twin<.65?S:D:y>52&&y<65?dx%2===0?Q:O:S
-        dot(x0+dx,y,24,id)
-        if(y===51||y===52||y===65)dot(x0+dx,y,25,Q)
-      }
-    }
-    for(const d of [10.5,29.5]){
-      const a=round(C+sign*d)
-      box(a-1,69,2,a+1,96,2,Q)
-      for(let y=70;y<=98;y+=5)dot(a,y,1,S)
-    }
-    for(const z of [3,24]){
-      box(x,2,z-1,x,66,z+1,S)
-      box(x+sign,2,z-1,x+sign,66,z+1,Q)
-    }
@@ -432,34 +387,0 @@
-  // Recessed door leaves leave both passages and the centre mullion legible.
-  for(const c of portals)for(const sign of sides){
-    const x=round(c+3.5*sign)
-    box(x,1,5,x,9,6,M)
-    for(const y of [2,7])dot(x,y,4,O)
-    const jamb=round(c+6.5*sign)
-    for(let y=3;y<=9;y+=2)dot(jamb,y,2,Q)
-  }
-  // Brass and stone dots articulate statue heads below the rail.
-  for(let i=0;i<28;i++){
-    const x=round(5+61*i/27)
-    dot(x,29,0,S);dot(x,27,0,O)
-  }
-  // Transept returns are pierced where the upper galleries terminate.
-  for(const side of sides)for(const s of sides){
-    const z=crossing+s*10
-    for(let n=0;n<2;n++){
-      const cx=round(C+side*(16+9*n))
-      for(let i=-4;i<=4;i++)for(let y=30;y<=49;y++){
-        const id=lancet(i,y-32,3,8,5.7)?i===0||y===40?S:vitrage(i,y):y===48?Q:S
-        dot(cx+i,y,z,id)
-        if(abs(i)===4)dot(cx+i,y,z+s,Q)
-      }
-    }
-  }
-  // Vertical ridges on the lead spire and four offsets around the octagonal lantern.
-  for(const side of sides)for(const s of sides){
-    const x=round(C+4.5*side)
-    for(let y=75;y<=92;y++){
-      dot(x,y,crossing+s*4,y===89?L:D)
-      dot(x-side,y,crossing+s*4,D)
-    }
-    for(let y=65;y<=73;y++)dot(x+side,y,crossing+s*3,D)
-  }
```
