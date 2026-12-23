// Dysk akrecyjny i cząstki korzystają z jednego układu współrzędnych.
// Trójkąt pokrywa ekran. Pozostałe wierzchołki to pojedyncze gwiazdy.
const kamera = `
uniform vec4 u; // czas, przesunięcie kamery x/y, faza przewijania
uniform vec4 v; // proporcje, skala, czas od dotknięcia, liczba kolumn
float impuls(){return exp(-v.z*2.5)*sin(v.z*7.);}
float skala(){
  float z=v.w<200.?min(1.,v.x*.65):min(1.,v.x*.52);
  return z*(.735+.032*sin(.8*u.x)+.4*exp(-4.*u.x)+.22*impuls()+.34*u.w);
}
vec2 srodek(){
  return vec2(v.w<200.?0.:.435,-.01)+vec2(.09,-.12)*u.yz+vec2(0.,.25*u.w);
}
mat2 obrot(float a){float c=cos(a),s=sin(a);return mat2(c,s,-s,c);}
float kat(){return .19+.057*sin(u.x*.61)-.19*u.z+.19*impuls();}
float nachylenie(){return .22+.05*sin(.52*u.x)+.16*u.z;}
float szczyt(float x){return exp(-x*x);}
`;

export const fala = {
  vertex: `#version 300 es
precision highp float;
${kamera}
out vec3 kolor;
out vec2 poz;
flat out float blask;
float hash(float n){return fract(sin(mod(n,8371.)*12.9898)*43758.5453);}
void main(){
  if(gl_VertexID<3){
    poz=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
    gl_Position=vec4(poz,0.,1.);
    blask=-1.; kolor=vec3(0.);
    return;
  }
  float i=float(gl_VertexID), a=hash(i), b=hash(i+77.), c=hash(i+1243.);
  float t=u.x, z=fract(b+t*(.09+.09*a)+.68*(1.-exp(-u.x*3.))+.22*(1.-exp(-v.z*3.)));
  float r=1.+(1.-z)*(1.-z)*3.6;
  float phi=a*6.283+z*z*4.8+t*.18;
  vec2 p=r*vec2(cos(phi),sin(phi));
  float size;
  if(i<v.w*v.w*.31){
    // Przednia część spirali przechodzi przed cieniem.
    p.y=p.y*nachylenie()+pow(c,5.)*.26*(hash(i+531.)-.5);
    float vis=smoothstep(.98,1.08,length(p))+step(p.y,0.);
    kolor=mix(vec3(.94,.28,.05),vec3(1.,.94,.77),c)*(.18+.56*c)*min(1.,vis);
    size=.53+pow(c,6.)*1.36;
    blask=step(.996,c);
  }else{
    p*=1.28;
    size=.66+pow(c,8.)*1.94;
    blask=step(.977,c);
    kolor=mix(vec3(.75,.85,1.),vec3(1.,.61,.33),a)*(.45+.27*sin(t*1.7+i));
    p*=1.-.25*z;
  }
  poz=srodek()+obrot(kat())*p*skala()/vec2(v.x,1.);
  vec2 delta=poz-vec2(2.*u.y,-2.*u.z);
  float d=length(delta*vec2(v.x,1.));
  float fala=szczyt((d-v.z*1.4)*8.)*exp(-v.z*1.5)+szczyt(d*4.)*smoothstep(0.,.1,length(u.yz));
  poz-=delta*min(.85,fala*.75);
  kolor*=smoothstep(.0,.09,z)*(1.-smoothstep(.9,1.,z))*(1.+4.*fala);
  gl_Position=vec4(poz,0.,1.);
  gl_PointSize=max(1.,size*v.y)*(2.+blask*8.);
}`,
  fragment: `#version 300 es
precision highp float;
${kamera}
in vec3 kolor;
in vec2 poz;
flat in float blask;
out vec4 pixel;
float hash(vec2 p){
  vec3 h=fract(p.xyx*vec3(.1031,.11369,.13787));
  h+=dot(h,h.yzx+19.19);
  return fract((h.x+h.y)*h.z);
}
float szum(vec2 p){
  vec2 a=floor(p),b=fract(p);
  b=b*b*(3.-2.*b);
  return mix(mix(hash(a),hash(a+vec2(1,0)),b.x),
             mix(hash(a+vec2(0,1)),hash(a+1.),b.x),b.y);
}
// Różnicowa rotacja i zmienny promień orbit. Dwie warstwy włókien
// poruszają się niezależnie od fazy fal gęstości.
float plazma(float r,float a,float t){
  float l=log(max(.01,r));
  vec2 q=vec2(18.*l+t*1.45+sin(a*3.+l*7.+t)*.35,a*2.2+3.*l);
  float f=szum(q)+.58*szum(q*2.6)+.39*szum(q*6.2)+.2*szum(q*13.);
  return .18+pow(f*.89,3.)*(.8+.35*sin(32.*l+2.*a+t*2.));
}
void main(){
  if(blask>=0.){
    vec2 p=(gl_PointCoord-.5)*(2.+blask*8.);
    float r=dot(p,p);
    float f=exp(-r*3.);
    if(blask>.5) f+=.2*exp(-r*.16)+.33*exp(-abs(p.x*p.y)*19.-r*.13);
    pixel=vec4(kolor*f,1.);
    return;
  }
  vec2 p=obrot(-kat())*((poz-srodek())*vec2(v.x,1.))/skala();
  float r=max(.001,length(p));
  float t=u.x+.8*(1.-exp(-u.x*4.))+.8*(1.-exp(-v.z*3.));
  float d=abs(r-1.);
  float a=atan(p.y,p.x);
  float jasnosc=.6+.33*p.x/r+.14*sin(3.*a+2.*t);
  // Obraz przeciwległej strony dysku zakrzywiony wokół cienia.
  float l=1.+d*(3.6+3.*max(0.,-p.y));
  float b=plazma(l,a-t*1.3/l,t);
  float glow=(.54*b+.25)*exp(-d*5.)*smoothstep(.985,1.03,r);
  glow+=2.8*exp(-d*115.)+.65*exp(-d*24.);
  float energia=glow*jasnosc;
  // Bliższa połowa płaszczyzny przecina sylwetkę. Zewnętrzny gaz jest
  // ciemniejszy i obraca się wolniej niż materia przy krawędzi.
  vec2 q=vec2(p.x,p.y/nachylenie());
  float R=max(.01,length(q));
  float theta=atan(q.y,q.x)-1.75*t/pow(max(R,1.),1.5);
  float pas=plazma(R,theta,t);
  float front=1.-smoothstep(-.04,.12,p.y)*(1.-smoothstep(1.,1.16,r));
  float goracy=exp(-abs(R-1.28)*1.32)*smoothstep(.94,1.25,R);
  energia+=(pas+.25)*front*goracy*(1.65+.7*p.x/R);
  energia+=.19*exp(-abs(p.y+.2)*5.)*exp(-abs(p.x)*.5);
  energia+=.28*exp(-abs(R-1.19)*26.)*front;
  energia+=.1*szum(p*8.+t*.15)*smoothstep(.96,1.5,r)*exp(-d*.8);
  energia*=1.+.85*impuls();
  vec3 kolorGaz=1.-exp(-vec3(2.8,1.02,.41)*energia);
  kolorGaz+=vec3(.42,.63,.78)*smoothstep(1.6,5.,energia);
  pixel=vec4(kolorGaz,1.);
}`,
};
