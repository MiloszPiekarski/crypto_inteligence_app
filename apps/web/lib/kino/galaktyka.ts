// Położenia punktów liczy GPU. Kolumny to promienie kamery, rzędy to odległość
// w głąb sceny. Druga warstwa ma inną prędkość i rozmiar w zależności od głębi.
export const fala = {
  vertex: `#version 300 es
precision highp float;
uniform vec4 u; // czas, przesunięcie kamery x/y, faza przewijania
uniform vec4 v; // proporcje, skala, czas od dotknięcia, liczba kolumn
out vec3 kolor;
out float blask;
float hash(float n){return fract(sin(mod(n,8371.)*12.9898)*43758.5453);}
float szczyt(float x){return exp(-x*x);}
void main(){
  float i=float(gl_VertexID);
  float a=hash(i), b=hash(i+77.), c=hash(i+1243.);
  float t=u.x, mx=u.y, my=u.z;
  float lot=exp(-t*3.3);
  float k=szczyt((t-.27)*12.)+.78*szczyt((t-.53)*12.)+.6*szczyt((t-.8)*12.);
  float x,y,size;
  // Dysk cząstek w płaszczyźnie nachylonej do osi obserwatora.
  // Znormalizowane wymiary odpowiadają proporcjom nieruchomego tła.
  float aspect=v.x;
  float scale=max(1.,aspect/2.345);
  float cx=v.w<200.?1.-1.327/aspect:.434;
  if(i<v.w*v.w*.52){
    float angle=a*6.283+t*(.45+.11*c)/(.6+b)+lot*1.6;
    float r=.71+pow(b,1.65)*1.08+.025*sin(4.*angle);
    float z=sin(angle);
    float s=(.48+.52*z);
    vec2 pos=r*vec2(cos(angle),.205*cos(angle)-.201*z);
    float mist=pow(c,6.)*.22+.021;
    pos.y+=mist*(hash(i+237.)-.5)+.022*sin(5.*angle-7.*r+t);
    pos*=scale*(1.+lot);
    vec2 pt=vec2(pos.x/aspect+cx,pos.y);
    vec2 delta=pt-vec2(2.*mx,-2.*my);
    float dist=length(delta*vec2(aspect,1.));
    float force=szczyt((dist-v.z*1.2)*10.)*exp(-v.z*1.5)+szczyt(dist*3.5);
    pt+=delta*force*.53;
    x=pt.x+mx*.04*s;
    y=pt.y+my*.05*s+.028*k*s;
    float vis=smoothstep(.69,.78,length(pos)/scale)+step(0.,z);
    kolor=mix(vec3(1.,.24,.025),vec3(1.,.8,.55),c)*(.15+force+pow(c,5.)*.92)*min(1.,vis);
    size=(.42+pow(c,6.)*1.24)*(.84+.22*z);
    blask=step(.997,c);
  }else{
    float depth=fract(c+t*.016+lot*.6);
    x=(a-.5)*2.56+mx*depth*.19;
    y=(b-.5)*2.52+my*depth*.18+u.w*depth*.5;
    float hover=szczyt(length(vec2((x-2.*mx)*aspect,y+2.*my))*4.)*smoothstep(.0,.05,abs(mx)+abs(my));
    blask=step(.987,depth);
    size=.53+pow(depth,9.)*1.7+hover*2.4;
    kolor=mix(vec3(.77,.87,1.),vec3(1.,.65,.37),a)*(.18+.13*sin(t*1.7+i)+.85*hover+.35*depth);
  }
  gl_Position=vec4(x,y,0.,1.);
  gl_PointSize=max(1.,size*v.y)*(2.+blask*9.);
}`,
  fragment: `#version 300 es
precision mediump float;
in vec3 kolor;
in float blask;
out vec4 pixel;
void main(){
  vec2 p=(gl_PointCoord-.5)*(2.+blask*9.);
  float r=dot(p,p);
  float f=exp(-r*4.);
  if(blask>.5) f+=.16*exp(-r*.16)+.33*exp(-abs(p.x*p.y)*19.-r*.13);
  pixel=vec4(kolor*f,1.);
}`,
};
