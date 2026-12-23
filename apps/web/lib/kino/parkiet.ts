import type { Dekoracja } from "./teatr";

// Pomieszczenia mają własne układy współrzędnych. Kamera może zbliżyć się do
// każdego z nich. Ruch kończyn, ekranów i świateł nie wymaga przesyłania siatki.
const vertex = `#version 300 es
precision highp float;
layout(location=0) in vec3 pozycja;
layout(location=1) in vec3 normalna;
layout(location=2) in vec3 farba;
layout(location=3) in vec2 uv;
layout(location=4) in vec3 dane;
uniform vec4 u;
uniform vec4 v;
uniform vec3 kamera;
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
  float part=dane.z;
  float f=t*1.12+id*1.7;
  float marsz=smoothstep(.07,.67,abs(cos(f)));
  float ruch=1.22*clamp(sin(f)*1.24,-1.,1.);
  if(part>0.){
    float krok=sin(10.*f)*marsz;
    if(part==2.||part==3.){
      float stopa=krok*(part==2.?1.:-1.);
      p.x+=.14*stopa;
      p.y+=.12*max(stopa,0.);
    }else if(part==4.||part==5.)p.z+=.15*krok*(part==4.?1.:-1.);
    else if(part==6.)p.y=1.015+(p.y-1.015)*smoothstep(.0,.14,abs(sin(1.9*f)));
    if(part!=7.){
      float kat=-.58*cos(f)+.22*sin(f*3.);
      p.xz=obrot(p.xz,kat);
      n.xz=obrot(n.xz,kat);
      p.y+=.047*abs(krok)+.025*sin(4.*f);
    }
    p.xz+=vec2(ruch,.78+.36*cos(f));
  }
  if(mat==8.){
    p.xz=obrot(p.xz,t*.76);
    p.y+=sin(t*2.)*.12;
  }
  lokalnie=p;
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
const fragment = `#version 300 es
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
  float t=u.x;
  vec3 p=lokalnie;
  vec2 ramka=min(tex,1.-tex)/max(fwidth(tex),vec2(.00001));
  float brzeg=1.-smoothstep(.0,1.1,min(ramka.x,ramka.y));
  float swiatlo=.55+.54*max(dot(n,normalize(vec3(-.4,.8,.26))),0.);
  vec3 c=barwa*swiatlo;
  c+=vec3(.10,.17,.32)*brzeg*.75;
  c+=akcent*.13*exp(-length(p-vec3(0.,1.5,-1.8)));
  c+=vec3(.80,.42,.16)*.55/(1.+6.*dot(p-vec3(0.,3.,-2.1),p-vec3(0.,3.,-2.1)));
  if(mat==1.){
    c+=barwa*(1.+.3*sin(t*3.4+p.x*3.+id));
  }else if(mat==2.){
    // Ekrany to ilustracje różnych rodzajów analizy, bez wartości liczbowych.
    vec2 q=tex-.5;
    c=vec3(.014,.04,.09)+akcent*(.08+.14*grid(tex*vec2(14.,7.)));
    float x=tex.x*11.-t;
    float sygnal=.24*sin(x*.69)+.092*cos(x*2.2)+.038*sin(x*6.);
    float kreska=abs(q.y-sygnal);
    if(id==1.||id==4.){
      float r=length(q*vec2(1.85,1.));
      float radar=mod(atan(q.y,q.x*1.85)+t*1.4,6.283);
      c+=akcent*(.6*exp(-radar*1.6)+.45*step(.88,fract(r*7.)))*step(r,.46);
      kreska=abs(r-.44);
    }else if(id==2.){
      float slup=.48+.32*sin(floor(tex.x*16.)+t*1.6);
      c+=akcent*step(tex.y,slup)*step(.23,fract(tex.x*16.))*.67;
    }
    c+=akcent*(exp(-kreska*19.)+.6*exp(-kreska*66.));
    c+=.27*akcent*exp(-abs(tex.x-fract(t*.23+id*.33))*20.);
  }else if(mat==3.&&n.y>.5){
    c*=.78-.33*grid(p.xz*1.42);
    c+=akcent*.19*exp(-abs(p.z+1.17)*1.86);
    c*=.45+.55*smoothstep(-1.5,-.5,p.z);
    c+=akcent*.11*exp(-abs(p.z-2.35)*6.);
    c+=akcent*.26*exp(-abs(abs(p.x)-2.7)*3.);
    if(id>=0.){
      float phase=1.12*t+id*1.7;
      vec2 robot=vec2(1.22*clamp(sin(phase)*1.24,-1.,1.),.78+.36*cos(phase));
      c*=1.-.92*exp(-length((p.xz-robot)*vec2(2.,3.)));
      c+=.24*akcent*exp(-length((p.xz-robot-vec2(0.,.51))*vec2(5.,2.)));
    }else c+=akcent*.48*exp(-abs(length(p.xz)-1.67)*3.);

  }else if(mat==4.){
    c=akcent*(.49+.64*max(0.,n.y)+.24*n.z)+.25*brzeg;
  }else if(mat==5.||mat==8.){
    c=akcent*(1.+.55*sin(p.y*4.+t*3.))+vec3(.25);
  }else if(mat==6.){
    c=vec3(.018,.025,.052);
  }
  if(v.w>=0.&&id!=v.w)c*=.53;
  pixel=vec4(c,1.);
}`;

function geometria(gl: WebGL2RenderingContext) {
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
  const stal = 0x364666,
    metal = 0x1e2945,
    noc = 0x0b1021,
    lampa = 0xffad55;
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
  for (id = 0; id < 5; id++) {
    bryla(0, -0.38, 0, 5.86, 0.71, 4.84, metal);
    bryla(0, -0.22, 0, 5.91, 0.055, 4.88, 0, 5);
    bryla(0, -0.055, 0, 5.98, 0.13, 4.93, stal, 3);
    bryla(0, 1.56, -2.34, 5.98, 3.12, 0.23, metal);
    bryla(0, 3.17, -2.31, 6.02, 0.17, 0.43, stal);
    bryla(0, 3.06, -2.05, 3.16, 0.07, 0.08, lampa, 1);
    if (id < 3) bryla(0, -1.55, 0, 5.77, 1.95, 4.72, metal, 9);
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
      bryla(s * 2.88, 0.38, 0.08, 0.14, 0.76, 4.59, metal);
      bryla(s * 2.88, 0.8, 0.13, 0.17, 0.035, 4.48, 0, 5);
      bryla(s * 1.29, 0.45, -1.19, 0.17, 0.9, 0.89, metal);
      bryla(s * 1.3, 0.15, -1.19, 0.18, 0.08, 0.9, 0, 5);
      bryla(s * 2.12, 1.33, -1.79, 0.73, 2.66, 0.75, noc);
      for (let j = 0; j < 8; j++) {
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
    ekran(0, 2.13, -2.13, 3.22, 1.42);
    bryla(0, 0.93, -1.1, 3.42, 0.16, 1.16, 0xa87347);
    bryla(0, 0.82, -0.54, 3.38, 0.037, 0.05, lampa, 1);
    for (const s of [-1, 0, 1]) {
      bryla(s * 1.04, 1.21, -1.16, 0.08, 0.36, 0.09, metal);
      ekran(s * 1.04, 1.41, -1.12, 0.87, 0.46);
      bryla(s * 1.04, 1.03, -0.72, 0.55, 0.04, 0.18, noc);
    }
    kwiat(id % 2 ? -2.31 : 2.31, 0.47);
    // Robot, stopy i ręce mają oddzielne fazy chodu.

    bryla(0, 0.52, 0, 0.5, 0.49, 0.39, 0, 4, 1);
    bryla(0, 1, 0, 0.77, 0.62, 0.61, 0, 4, 1);
    bryla(0, 1, 0.31, 0.65, 0.38, 0.05, noc, 6, 1);
    bryla(0, 0.53, 0.2, 0.33, 0.15, 0.04, noc, 6, 1);
    bryla(0, 1.42, 0, 0.045, 0.23, 0.045, stal, 0, 1);
    bryla(0, 1.56, 0, 0.105, 0.105, 0.105, 0, 5, 1);
    for (const s of [-1, 1]) {
      bryla(s * 0.137, 1.015, 0.346, 0.085, 0.17, 0.025, 0, 5, 6);
      bryla(s * 0.159, 0.19, 0.026, 0.19, 0.28, 0.33, metal, 0, s === 1 ? 2 : 3);
      bryla(s * 0.36, 0.51, 0, 0.16, 0.36, 0.26, 0, 4, s === 1 ? 4 : 5);
    }
    for (let j = 0; j <= id; j++) bryla((j - id * 0.5) * 0.24, -0.48, 2.44, 0.13, 0.15, 0.05, 0, 5);
  }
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
