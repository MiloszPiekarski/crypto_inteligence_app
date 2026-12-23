import type { Dekoracja } from "./teatr";

// Pomieszczenia mają własne układy współrzędnych. Kamera może zbliżyć się do
// każdego z nich. Ruch kończyn, ekranów i świateł nie wymaga przesyłania siatki.
export const vertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 pozycja;
layout(location=1) in vec3 normalna;
layout(location=2) in vec3 farba;
layout(location=3) in vec2 uv;
layout(location=4) in vec3 dane;
uniform vec4 u;
uniform vec4 v;
uniform vec3 kamera;
uniform vec4 rzut;
uniform vec3 pigment;
out vec3 barwa;
out vec2 tex;
out vec3 lokalnie;
out vec3 n;
out vec3 akcent;
flat out float mat;
flat out float id;
vec2 obrot(vec2 p,float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c)*p;}
vec2 pokoj(float i){
 if(i<0.)return vec2(0.,2.72);
 return i<3.?vec2(6.25*(i-1.),-2.75):vec2(6.25*(i==3.?-1.:1.),2.75);
}
void main(){
  id=dane.x;mat=dane.y;
  float t=u.x;
  vec3 p=pozycja;
  n=normalna;
  akcent=id==0.?vec3(.18,.68,1.):id==1.?vec3(1.,.31,.12):id==2.?vec3(.15,1.,.69):id==3.?vec3(.66,.37,1.):id==4.?vec3(1.,.69,.12):vec3(.34,.63,1.);
  bool plan=rzut.z>0.;
  if(plan)akcent=pigment;
  bool panorama=plan && v.y>.5;
  if(panorama && v.z>0.){
    // Hologram na środku sali. Osobne rzuty pierścieni i chmury punktów.
    float i=float(gl_VertexID);
    id=v.z;
    float a=i*2.399963, h=fract(i/1200.)*2.-1.;
    float r=sqrt(max(0.,1.-h*h));
    vec3 q=vec3(r*cos(a),h,r*sin(a));
    if(id==2.||id==9.) q=vec3(.82*cos(a),h*.84,.82*sin(a))*(.81+.23*sin(h*8.-t*2.));
    if(id==4.||id==6.) q=vec3(cos(a)*(.69+.32*cos(h*3.14)),.34*sin(h*3.14),sin(a)*(.69+.32*cos(h*3.14)));
    if(id==3.||id==10.) q/=max(.01,max(abs(q.x),max(abs(q.y),abs(q.z))))*1.23;
    if(id==5.||id==7.) q*=.92+.16*cos(5.*a+t)+.14*sin(9.*h+t);
    if(id==8.||id==11.) q.xz*=.22+.91*abs(h);
    q.xz=obrot(q.xz,t*.52+u.y*.62);
    q.yz=obrot(q.yz,.33+.24*sin(t*.6+id));
    q=q*.82+vec3(0.,1.12+.044*sin(t*2.),0.);
    if(i>=1200.){
      float k=i-1200.;
      float ring=floor(k/200.);
      float l=k*.031416+ring*2.+t*(.38+ring*.24);
      q=vec3(cos(l),0.,sin(l))*(.75+ring*.16);
      q.y=.055+ring*.021;
    }
    q.yz=obrot(q.yz,.29);
    float d=1.-q.z*.078;
    gl_Position=vec4(rzut.xy*d+q.xy*rzut.zw,-q.z*.061,d);
    gl_PointSize=(2.75+.9*q.z+.6*sin(t*2.+a))*v.w;
    barwa=mix(pigment,vec3(1.),.23+.19*cos(a*3.+t));
    tex=uv;lokalnie=q;
    mat=17.;
    return;
  }
  if(mat>=11.&&!panorama){gl_Position=vec4(4.,4.,4.,1.);return;}
  float part=mod(dane.z,10.);
  float agent=floor(dane.z/10.);
  if(panorama && part<=0.){gl_Position=vec4(4.,4.,4.,1.);return;}
  float f=t*.78+id*1.7;
  float marsz=smoothstep(.06,.5,abs(cos(f)));
  float ruch=1.49*clamp(sin(f)*1.07,-1.,1.);
  if(part>0.){
    bool wDrodze=agent==0.;
    float krok=sin(10.*f)*marsz;
    float strona=part==2.||part==4.?1.:-1.;
    if(part==2.||part==3.){
      float a=wDrodze?.53*krok*strona:0.;
      p.yz=obrot(p.yz-vec2(.48,0.),a)+vec2(.48,0.);
      n.yz=obrot(n.yz,a);
    }else if(part==4.||part==5.){
      float a=wDrodze?-.45*krok*strona: -1.24+.22*sin(t*3.4+id+agent*5.+strona);
      p.yz=obrot(p.yz-vec2(.85,0.),a)+vec2(.85,0.);
      n.yz=obrot(n.yz,a);
    }else if(part==6.){
      float glowa=.34*sin(f*2.+agent);
      if(!wDrodze)glowa+=2.51*smoothstep(.62,.96,sin(.88*t+agent*3.+id));
      p.xz=obrot(p.xz,glowa);
      n.xz=obrot(n.xz,glowa);
    }
    float kat=wDrodze?1.52*clamp(cos(f)*3.,-1.,1.):3.14+.16*cos(f*2.+agent*2.);
    if(panorama){
      if(!wDrodze) kat=agent==1.?-1.12:1.12;
      else kat*=.77;
    }
    p.xz=obrot(p.xz,kat);
    n.xz=obrot(n.xz,kat);
    p.y+=wDrodze?.019*abs(krok):.009*sin(t*4.+agent);
    if(panorama){
      if(mat==16.) p.y=.004;
      p.xz+=wDrodze?vec2(ruch*1.15,1.15+.28*cos(f)):vec2(agent==1.?-2.05:2.05,-.6);
    }else p.xz+=wDrodze?vec2(ruch,1.25+.15*cos(f)):vec2(agent==1.?-1.02:1.02,-.21);
  }
  if(mat==8.){
    p.xz=obrot(p.xz,t*.76);
    p.y+=sin(t*2.)*.12;
  }
  lokalnie=p;
  tex=uv;
  barwa=farba;
  if(plan){
    // Pochylenie i obrót kamery zmieniają się na czas lotu nad piętrem.
    if(mat==10.){
      // Pas komunikacyjny łączy kolejne pomieszczenia podczas oddalenia.
      if(u.w<=.05 || (dane.z<0. && mod(id+1.,v.x)<.5) || (dane.z==0. && id+v.x>=12.)){
        gl_Position=vec4(3.,3.,3.,1.);
      }else{
        gl_Position=vec4(rzut.xy+vec2(p.x,p.y-.8)*rzut.zw,.92,1.);
      }
      return;
    }
    if(panorama){
      // Rzut na podłogę obserwatorium, ze zbiegiem przy oknie.
      p.xz=obrot(p.xz,.053*u.y+.14*u.w);
      p.yz=obrot(p.yz,.29);
      float d=1.-p.z*.078;
      gl_Position=vec4(rzut.xy*d+p.xy*rzut.zw,-p.z*.061,d);
      return;
    }
    p.y-=.97;
    p.xz=obrot(p.xz,.46*(1.-u.w)+u.y*.26+.038*sin(t*.58)*(1.-u.w));
    p.yz=obrot(p.yz,.53+.51*u.w);
    gl_Position=vec4(rzut.xy+p.xy*rzut.zw,-p.z*.105,1.);
    return;
  }
  p.xz+=pokoj(id);
  if(id<0.)p.y-=.25;
  if(id>=0.&&id<3.)p.y+=2.4;
  p.y-=1.24-.43636*kamera.y+.19*kamera.z;
  float start=max(0.,t-.095*(id+1.));
  p.y-=5.*exp(-start*8.)*cos(start*11.);
  p.xz-=kamera.xy;
  p.y-=.99;
  p.xz=obrot(p.xz,.17+.32*u.y+.07*sin(t*.53)+.24*exp(-t*2.));
  p.yz=obrot(p.yz,.51+u.z*.21+u.w*.08);
  float zoom=mix(12.2,6.35,kamera.z);
  float skala=max(zoom,zoom*.60*v.x);
  float d=1.-p.z*.009;
  gl_Position=vec4(p.x/skala,p.y/skala*v.x,-p.z*.048,d);
  if(v.w>=0.&&(id!=v.w||mat==9.)&&kamera.z>.77)gl_Position=vec4(2.,2.,2.,1.);
  tex=uv;
  barwa=farba;
}`;
export const fragment = `#version 300 es
precision highp float;
uniform vec4 u;
uniform vec4 v;
in vec3 barwa;
in vec2 tex;
in vec3 lokalnie;
in vec3 n;
in vec3 akcent;
flat in float mat;
flat in float id;
out vec4 pixel;
float grid(vec2 p){vec2 a=abs(fract(p)-.5)/max(fwidth(p),vec2(.001));return 1.-smoothstep(.0,.8,min(a.x,a.y));}
void main(){
  if(mat==17.){
    float b=1.-smoothstep(.04,.50,length(gl_PointCoord-.5));
    pixel=vec4(barwa,1.)*b;
    return;
  }
  float t=u.x;
  vec3 p=lokalnie;
  vec2 ramka=min(tex,1.-tex)/max(fwidth(tex),vec2(.00001));
  float brzeg=1.-smoothstep(.0,1.1,min(ramka.x,ramka.y));
  float swiatlo=.55+.54*max(dot(n,normalize(vec3(-.4,.8,.26))),0.);
  vec3 c=barwa*swiatlo;
  c+=vec3(.22,.21,.195)*brzeg*.47;
  c+=vec3(.58,.29,.12)*exp(-3.*abs(2.91-p.y))*exp(-1.2*abs(p.z+2.1));
  c+=akcent*.13*exp(-length(p-vec3(0.,1.5,-1.8)));
  c+=vec3(.80,.42,.16)*.55/(1.+6.*dot(p-vec3(0.,3.,-2.1),p-vec3(0.,3.,-2.1)));
  if(mat==1.||mat==12.){
    c+=barwa*(1.+.3*sin(t*3.4+p.x*3.+id));
  }else if(mat==2.||mat==13.){
    // Ekrany to ilustracje różnych rodzajów analizy, bez wartości liczbowych.
    vec2 q=tex-.5;
    c=vec3(.014,.04,.09)+akcent*(.08+.14*grid(tex*vec2(14.,7.)));
    float x=tex.x*11.-t+floor(p.x/1.96)*2.9+floor(p.y*.35)*.53;
    if(mat==13.&&p.x<0.) x+=2.5;
    float sygnal=.24*sin(x*.69)+.092*cos(x*2.2)+.038*sin(x*6.);
    float kreska=abs(q.y-sygnal);
    if(mat==13. && p.x>0.){
      c=vec3(.03,.08,.15)+vec3(.16,.45,.8)*grid(tex*vec2(9.,6.))*.25;
      for(int j=0;j<3;j++){
        float l=float(j);
        float d=abs(q.y-.22*sin(x*.68+l)*cos(x*.22+l*.5)-.055*sin(4.*x+l));
        c+=mix(vec3(.19,.65,1.),vec3(1.,.51,.12),l*.5)*exp(-d*55.);
      }
      kreska=abs(q.y-sygnal);
    }else if(mat==13.||id==2.||id==8.||id==9.){
      float r=length(q*vec2(1.85,1.));
      float radar=mod(atan(q.y,q.x*1.85)+t*1.4,6.283);
      c+=akcent*(.6*exp(-radar*1.6)+.45*step(.88,fract(r*7.)))*step(r,.46);
      kreska=abs(r-.44);
    }else if(id==1.||id==4.||id==10.){
      float slup=.48+.32*sin(floor(tex.x*16.)+t*1.6+floor(p.x/1.96)*2.9);
      c+=akcent*step(tex.y,slup)*step(.23,fract(tex.x*16.))*.67;
    }
    else if(id==0.||id==6.||id==11.){
      vec2 r=q*vec2(2.,1.);
      float d=length(r);
      float phi=atan(r.x,sqrt(max(0.,.18-d*d)))+t*.7;
      c+=akcent*step(d,.425)*(.15+.62*grid(vec2(phi*2.,r.y*11.))+.4*d);
      kreska=abs(d-.42);
    }
    c+=akcent*(exp(-kreska*19.)+.6*exp(-kreska*66.));
    c+=.27*akcent*exp(-abs(tex.x-fract(t*.23+id*.33))*20.);
  }else if((mat==3.||mat==14.)&&n.y>.5){
    c=vec3(.085,.108,.16)*(1.-.52*grid(p.xz*1.42));
    c+=vec3(.47,.23,.064)*exp(-abs(abs(p.x)-2.9)*3.5)*(.65+.35*sin(p.z*6.));
    c+=vec3(.19,.29,.46)*exp(-abs(abs(p.x)-4.9)*1.45);
    c+=akcent*.085*pow(.5+.5*cos(p.x*16.+t),5.)*exp(-abs(p.z)*.62);
    c+=akcent*.19*exp(-abs(p.z+1.17)*1.86);
    c*=.45+.55*smoothstep(-1.5,-.5,p.z);
    c+=akcent*.11*exp(-abs(p.z-2.35)*6.);
    c+=akcent*.26*exp(-abs(abs(p.x)-2.7)*3.);
    if(id>=0.){
      float phase=.78*t+id*1.7;
      vec2 pos=vec2(1.49*clamp(sin(phase)*1.07,-1.,1.),1.25+.15*cos(phase));
      vec2 st=vec2(abs(p.x)-1.02,p.z+.21);
      c*=1.-.91*exp(-length((p.xz-pos)*vec2(2.,3.)));
      c*=1.-.83*exp(-length(st*vec2(2.3,2.)));
      c+=.21*akcent*exp(-abs(p.z-.5))*exp(-abs(st.x)*2.);
    }else c+=akcent*.48*exp(-abs(length(p.xz)-1.67)*3.);

  }else if(mat==4.){
    c=akcent*(.49+.64*max(0.,n.y)+.24*n.z)+.25*brzeg;
  }else if(mat==5.||mat==8.){
    c=akcent*(1.+.55*sin(p.y*4.+t*3.))+vec3(.25);
  }else if(mat==6.){
    c=vec3(.018,.025,.052);
  }
  if(mat==15.){
    // Panorama nocnego miasta po drugiej stronie szyb.
    float col=floor((p.x+20.)*2.5);
    float h=fract(sin(col*14.19)*275.81)*2.6+1.4;
    vec2 okno=vec2(p.x*14.,p.y*9.);
    float ziarno=fract(sin(dot(floor(okno),vec2(16.15,82.47)))*4528.4);
    c=mix(vec3(.18,.26,.43),vec3(.018,.04,.12),smoothstep(0.,4.,p.y));
    if(p.y<h){
      c=vec3(.018,.039,.08);
      c+=mix(vec3(.19,.51,.84),vec3(.97,.62,.27),step(.89,ziarno))*step(.31,fract(okno.x))*step(.58,fract(okno.y))*smoothstep(.5,.93,ziarno)*(.86+.14*sin(t+col));
    }
    c+=.08*akcent*exp(-abs(p.y-1.5));
  }
  if(mat==10.){
   vec2 q=abs(tex-.5);
   float rail=max(q.x,q.y);
   c=vec3(.12,.115,.11)+akcent*.26*step(.38,rail)+vec3(1.,.63,.36)*.71*exp(-abs(fract(tex.x+tex.y-t*.47)-.5)*24.);
  }
  if(v.y>.5){
    // Podświetlenie z lamp przy podłodze i refleksy ekranów.
    float lamp=exp(-abs(abs(p.x)-2.87)*4.-abs(p.z+1.85)*1.65);
    c+=vec3(.72,.29,.08)*lamp;
    c+=akcent*.19*exp(-abs(p.y-1.46)*3.-abs(p.z+.79)*1.55);
    if(mat==0.||mat==11.){c*=vec3(.91,.92,1.03)*(.76+.23*n.y);c+=brzeg*.043;}
    if(mat==2.||mat==13.) c*=.84+.16*sin(tex.y*235.);
    if(mat==3.||mat==14.)c+=vec3(.62,.28,.083)*exp(-abs(abs(p.x)-2.76)*7.)*exp(-p.z*.34);
    c=pow(max(c,vec3(0.)),vec3(1.08));
  }
  if(mat==16.){
    float a=1.-smoothstep(.08,.5,length(tex-.5));
    pixel=vec4(.008,.015,.026,1.)*(.84*a);
    return;
  }
  if(v.w>=0.&&id!=v.w)c*=.53;
  pixel=vec4(c,1.);
}`;

export function geometria(gl: WebGL2RenderingContext, nr?: number) {
  const punkty: number[] = [];
  let id = 0;
  // Sześć ścian znormalizowanych dla materiału i lokalnego układu ekranu.
  function bryla(
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    d: number,
    kolor: number,
    mat = 0,
    czesc = 0,
  ) {
    const r = (kolor >> 16) / 255,
      g = ((kolor >> 8) & 255) / 255,
      b = (kolor & 255) / 255;
    for (let i = 0; i < 6; i++) {
      const znak = i % 2 ? 1 : -1;
      for (const j of [0, 1, 2, 2, 1, 3]) {
        const a = j % 2,
          bok = j >> 1;
        const X = i < 2 ? znak * 0.5 : a - 0.5;
        const Y = i >= 2 && i < 4 ? znak * 0.5 : bok - 0.5;
        const Z = i >= 4 ? znak * 0.5 : i < 2 ? a - 0.5 : bok - 0.5;
        punkty.push(
          x + X * w,
          y + Y * h,
          z + Z * d,
          i < 2 ? znak : 0,
          i >= 2 && i < 4 ? znak : 0,
          i >= 4 ? znak : 0,
          r,
          g,
          b,
          a,
          bok,
          id,
          mat,
          czesc,
        );
      }
    }
  }
  const stal = 0x605d56,
    metal = 0x2e2e32,
    noc = 0x131319,
    lampa = 0xffba72;
  function ekran(x: number, y: number, z: number, w: number, h: number) {
    bryla(x, y, z, w + 0.12, h + 0.12, 0.115, noc);
    bryla(x, y, z + 0.065, w, h, 0.025, 0, 2);
  }
  function kwiat(x: number, z: number) {
    bryla(x, 0.24, z, 0.54, 0.48, 0.54, stal);
    bryla(x, 0.49, z, 0.48, 0.035, 0.48, noc);
    for (let i = 0; i < 11; i++) {
      const r = 0.1 + (0.16 * (i % 3)) / 2;
      const h = 0.25 + (0.37 - r) * 2.3;
      bryla(
        x + Math.cos(i * 2) * r,
        0.49 + h / 2,
        z + Math.sin(i * 2) * r,
        0.115,
        h,
        0.14,
        i % 2 ? 0x3bc59b : 0x19826c,
      );
    }
  }
  for (id = nr ?? 0; id < (nr === undefined ? 5 : nr + 1); id++) {
    if (nr !== undefined) {
      bryla(5.65, 0, 0, 6.2, 0.45, 0.01, metal, 10, -10);
      bryla(0, -3.76, 0, 0.5, 4.9, 0.01, metal, 10, 0);
    }
    if (nr !== undefined) {
      // Wspólna podłoga, przeszklenia, szafy, lampy i konsole poza planem makiety.
      bryla(0, -0.11, 0, 40, 0.22, 15, stal, 14);
      bryla(0, 2.8, -4.2, 40, 6, 0.15, noc, 15);
      bryla(0, 3.68, -2.5, 40, 0.93, 0.4, metal, 11);
      for (const znak of [-1, 1]) {
        for (let k = 0; k < 11; k++) {
          const x = znak * (3.12 + 1.52 * k);
          bryla(x, 1.52, -2.46, 0.115, 3.7, 0.2, noc, 11);
          bryla(x + 0.05 * znak, 1.53, -2.32, 0.025, 2.95, 0.06, lampa, 12);
          bryla(x + 0.73 * znak, 3.18, -2.38, 1.38, 0.046, 0.14, lampa, 12);
          bryla(x + 0.73 * znak, 0.12, -2.18, 1.4, 0.22, 0.4, metal, 11);
        }
        for (let j = 0; j < 3; j++) {
          const x = znak * (4.15 + 2.36 * j);
          bryla(x, 0.54, -0.75, 2.28, 1.06, 1.2, 0x242836, 11);
          bryla(x, 1.07, -0.75, 2.31, 0.12, 1.25, 0xad7040, 11);
          bryla(x, 0.94, -0.14, 2.25, 0.04, 0.03, lampa, 12);
          for (let i = 0; i < 5; i++) {
            bryla(x - 0.8 + i * 0.38, 0.5, -0.14, 0.31, 0.71, 0.056, noc, 11);
            for (let r = 0; r < 4; r++)
              bryla(
                x - 0.8 + i * 0.38,
                0.26 + r * 0.16,
                -0.105,
                0.22,
                0.022,
                0.025,
                r === 0 ? lampa : 0x45748d,
                12,
              );
          }
          bryla(x, 1.52, -1.08, 0.12, 0.8, 0.18, noc, 11);
          bryla(x, 1.92, -1.04, 1.98, 1.12, 0.12, noc, 11);
          bryla(x, 1.92, -0.965, 1.91, 1.05, 0.04, 0, 13);
          bryla(x, 1.14, -0.49, 0.72, 0.04, 0.28, metal, 11);
        }
      }
    }
    bryla(0, -0.38, 0, 5.86, 0.71, 4.84, metal);
    bryla(0, -0.22, 0, 5.91, 0.055, 4.88, 0, 5);
    bryla(0, -0.055, 0, 5.98, 0.13, 4.93, stal, 3);
    bryla(0, 1.56, -2.34, 5.98, 3.12, 0.23, metal);
    bryla(0, 3.17, -2.31, 6.02, 0.17, 0.43, stal);
    bryla(0, 3.06, -2.05, 3.16, 0.07, 0.08, lampa, 1);
    if (nr === undefined && id < 3) bryla(0, -1.55, 0, 5.77, 1.95, 4.72, metal, 9);
    // Segmenty nadproża, szafki i stosy dokumentów.
    for (const j of [-2, -1, 0, 1, 2]) bryla(j * 1.16, 3.27, -2.31, 1.13, 0.06, 0.39, metal);
    const sx = id % 2 ? 1 : -1;
    bryla(sx * 2.41, 0.46, 0.95, 0.62, 0.9, 1.7, metal);
    bryla(sx * 2.41, 0.93, 0.95, 0.66, 0.07, 1.78, 0xb78558);
    for (let j = 0; j < 6; j++) {
      bryla(
        sx * 2.41,
        1.12 + (j % 2) * 0.04,
        0.32 + j * 0.13,
        0.38,
        0.31 + (j % 2) * 0.08,
        0.105,
        j % 3 ? 0x975b3f : 0xe3b379,
      );
      bryla(sx * 2.41, 1 + j * 0.054, 1.44, 0.44, 0.045, 0.55, j % 2 ? 0xf8d7a8 : 0xa8835d);
    }
    for (const s of [-1, 1]) {
      bryla(s * 2.85, 1.55, -2.13, 0.28, 3.19, 0.38, stal);
      bryla(s * 2.88, 1.54, -1.91, 0.08, 2.68, 0.04, lampa, 1);
      if (s < 0 && (id === 2 || id === 6 || id === 8 || id === 9)) {
        for (const k of [-1, 0, 1]) {
          bryla(-2.75, 1.32, k * 0.84 - 0.45, 0.35, 2.64, 0.8, noc);
          for (let j = 0; j < 9; j++) {
            bryla(-2.57, 0.25 + j * 0.26, k * 0.84 - 0.45, 0.02, 0.17, 0.63, metal);
            bryla(-2.54, 0.25 + j * 0.26, k * 0.84 - 0.58, 0.03, 0.038, 0.25, 0, 5);
          }
        }
      } else if (s < 0 && id !== 0 && id !== 7) {
        bryla(-2.88, 1.39, -0.78, 0.14, 2.78, 2.98, metal);
        for (let k = 0; k < 7; k++) bryla(-2.78, 1.52, -2 + k * 0.4, 0.07, 2.5, 0.09, 0x9a704b);
        bryla(-2.88, 2.83, -0.78, 0.18, 0.04, 3, lampa, 1);
      }
      bryla(s * 2.88, 0.38, 0.08, 0.14, 0.76, 4.59, metal);
      bryla(s * 2.88, 0.8, 0.13, 0.17, 0.035, 4.48, 0, 5);
      bryla(s * 1.29, 0.45, -1.19, 0.17, 0.9, 0.89, metal);
      bryla(s * 1.3, 0.15, -1.19, 0.18, 0.08, 0.9, 0, 5);
      if (id === 5 || id === 7 || id === 11) {
        // Regały w archiwum, czytelni i sali rozmów.
        for (let j = 0; j < 5; j++) {
          bryla(s * 2.13, 0.23 + j * 0.53, -1.95, 0.87, 0.055, 0.6, 0xb38c5e);
          for (let k = 0; k < 6; k++)
            bryla(
              s * 2.13 - 0.32 + k * 0.127,
              0.44 + j * 0.53,
              -1.91,
              0.099,
              0.31 + 0.055 * ((j + k) % 3),
              0.36,
              [0x735644, 0xded1b9, 0xb98663, 0x707f84][(k + j) % 4] ?? metal,
            );
        }
        continue;
      }
      if (id === 0 || id === 3 || id === 4) {
        for (let j = 0; j < 3; j++) ekran(s * 2.19, 0.7 + j * 0.79, -1.99, 0.79, 0.62);
        continue;
      }
      bryla(s * 2.12, 1.33, -1.79, 0.73, 2.66, 0.75, noc);
      for (let j = 0; j < 8; j++) {
        if (id === 10) {
          bryla(s * 2.12, 0.23 + j * 0.315, -1.39, 0.66, 0.295, 0.07, stal);
          bryla(s * 2.12, 0.23 + j * 0.315, -1.32, 0.16, 0.06, 0.05, lampa, 1);
          continue;
        }
        bryla(s * 2.12, 0.23 + j * 0.315, -1.39, 0.64, 0.25, 0.07, metal);
        bryla(
          s * 2.12 - 0.14,
          0.24 + j * 0.315,
          -1.34,
          0.26,
          0.029,
          0.03,
          j % 3 === 0 ? lampa : 0x4697fe,
          1,
        );
        bryla(s * 2.12 + 0.22, 0.24 + j * 0.315, -1.34, 0.052, 0.05, 0.03, 0, 5);
      }
    }
    if (id % 3 === 0) ekran(0, 2.13, -2.13, 3.22, 1.48);
    else if (id % 3 === 1) for (const i of [-1, 1]) ekran(i * 0.83, 2.13, -2.13, 1.49, 1.38);
    else {
      ekran(-0.55, 2.13, -2.13, 2.07, 1.46);
      for (const i of [-1, 1]) ekran(1.12, 2.13 + i * 0.4, -2.13, 0.92, 0.65);
    }
    for (const x of [-1, 1]) {
      bryla(x * 0.97, 0.9, -0.76, 0.18, 0.22, 0.19, 0xfadeba);
      bryla(x * 1.56, 1.1, -0.98, 0.12, 0.19, 0.13, 0xf3e8d5);
    }
    bryla(0, 0.93, -1.1, 3.42, 0.16, 1.16, 0xa87347);
    bryla(0, 0.82, -0.54, 3.38, 0.037, 0.05, lampa, 1);
    for (const s of [-1, 0, 1]) {
      bryla(s * 1.04, 1.21, -1.16, 0.08, 0.36, 0.09, metal);
      ekran(s * 1.04, 1.41, -1.12, 0.87, 0.46);
      bryla(s * 1.04, 1.03, -0.72, 0.55, 0.04, 0.18, noc);
    }
    kwiat(id % 2 ? -2.31 : 2.31, 0.47);
    // Sylwetki w skali makiety. Kanał dziesiątek oznacza stanowisko,
    // jednostki opisują korpus, nogi, ręce i głowę.
    for (let a = 0; a < 3; a++) {
      const part = a * 10,
        kurtka = [0xff842d, 0x54e7ce, 0x699cff, 0xd682ff, 0xffcc3c][(id + a * 2) % 5] ?? stal;
      const twarz = metal;
      // Miękki cień styku pod każdą sylwetką.
      bryla(0, 0, 0, 1.18, 0.001, 0.98, 0, 16, part + 7);
      bryla(0, 0.68, 0, 0.32, 0.43, 0.26, kurtka, 0, part + 1);
      bryla(0, 0.68, 0.14, 0.22, 0.13, 0.025, noc, 0, part + 1);
      bryla(0, 0.91, 0, 0.2, 0.11, 0.17, metal, 0, part + 1);
      bryla(0, 1.14, 0, 0.46, 0.39, 0.394, kurtka, 0, part + 6);
      bryla(0, 1.14, 0.205, 0.399, 0.285, 0.038, noc, 6, part + 6);
      bryla(0, 1.14, -0.196, 0.28, 0.075, 0.018, metal, 0, part + 6);
      bryla(0, 1.41, 0, 0.029, 0.18, 0.029, metal, 0, part + 6);
      bryla(0, 1.5, 0, 0.069, 0.069, 0.069, kurtka, 1, part + 6);
      for (const s of [-1, 1]) {
        bryla(s * 0.082, 1.14, 0.229, 0.046, 0.114, 0.018, 0xbcffff, 1, part + 6);
        bryla(s * 0.235, 1.11, 0, 0.05, 0.19, 0.18, metal, 0, part + 6);
        bryla(s * 0.265, 1.11, 0, 0.03, 0.105, 0.116, kurtka, 1, part + 6);
      }
      for (const dir of [-1, 1]) {
        const j = dir === 1 ? 0 : 1;
        bryla(dir * 0.084, 0.28, 0, 0.134, 0.45, 0.158, metal, 0, part + 2 + j);
        bryla(dir * 0.084, 0.058, 0.018, 0.139, 0.095, 0.205, noc, 0, part + 2 + j);
        bryla(dir * 0.212, 0.72, 0, 0.099, 0.33, 0.142, kurtka, 0, part + 4 + j);
        bryla(dir * 0.212, 0.51, 0.026, 0.088, 0.11, 0.107, twarz, 0, part + 4 + j);
      }
    }
    for (let j = 0; j <= id; j++) bryla((j - id * 0.5) * 0.24, -0.48, 2.44, 0.13, 0.15, 0.05, 0, 5);
  }
  if (nr === undefined) {
    id = -1;
    bryla(0, -0.32, 0, 5.91, 0.56, 4.87, metal);
    bryla(0, -0.02, 0, 5.95, 0.09, 4.9, stal, 3);
    for (let i = 0; i < 32; i++) {
      const a = (i * Math.PI) / 16;
      bryla(Math.cos(a) * 1.67, 0.12, Math.sin(a) * 1.67, 0.24, 0.2, 0.24, metal);
      bryla(Math.cos(a) * 1.67, 0.24, Math.sin(a) * 1.67, 0.14, 0.04, 0.14, 0, 5);
    }
    for (let i = 0; i < 210; i++) {
      const a = i * 2.4,
        h = 1 - (2 * i) / 210,
        r = Math.sqrt(1 - h * h);
      bryla(Math.cos(a) * r, 1.68 + h, Math.sin(a) * r, 0.055, 0.055, 0.055, 0, 8);
    }
  }
  const bufor = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, bufor);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(punkty), gl.STATIC_DRAW);
  let offset = 0;
  [3, 3, 3, 2, 3].forEach((n, i) => {
    gl.enableVertexAttribArray(i);
    gl.vertexAttribPointer(i, n, gl.FLOAT, false, 56, offset);
    offset += n * 4;
  });
  return { bufor, liczba: punkty.length / 14 };
}

export const parkiet: Dekoracja = { vertex, fragment, geometria };
