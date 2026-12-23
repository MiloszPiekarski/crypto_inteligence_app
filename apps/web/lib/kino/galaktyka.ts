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
  if(i<v.w*v.w*.52){
    float q=mod(i,v.w)/v.w;
    float d=floor(i/v.w)/(v.w*.52);
    // Swobodny pył pomiędzy pasmami na siatce.
    float pyl=step(.58,a);
    d=fract(d+(c-.5)*pyl*.09+lot*.18+u.w*.085);
    float z=1./(.25+.75*d);
    x=(q-.5)*2.55+(b-.5)*pyl*.055;
    x+=(hash(i+7.)-.5)*.006;
    float X=x*z+mx*.29+t*.11;
    float Z=z*3.4+t*.46;
    float f=sin(X*3.4+Z*1.5)+.53*sin(X*5.-Z*2.2)+.26*sin(X*13.+Z*2.1+t*.9)+.09*sin(X*28.-Z*4.);
    float h=.21*f+.08*sin(X*2.+t);
    h+=pyl*(b-.5)*(.11+c*c*c*.34);
    float r=length(vec2(x-mx*1.5,(d-.62+my*.67)*.86));
    float l=szczyt((r-v.z*1.3)*12.)*exp(-v.z*1.5);
    h+=l*.29+.15*szczyt(r*4.);
    y=-.11+(.13+h-.96*d+abs(x)*.42)/z-.24+my*.1+u.w*.23;
    y+=.055*k*sin(d*12.-t*5.);
    x+=.035*mx*d;
    float crest=pow(max(0.,1.-abs(sin(8.*Z+f*.55))),5.);
    float energy=.21+crest*1.05+pow(b,14.)*1.28+.55*l+.3*k+.55*szczyt((d-.63)*36.);
    vec3 cold=mix(vec3(.20,.34,.92),vec3(.78,.45,1.),smoothstep(-1.,.3,x));
    vec3 warm=mix(vec3(1.,.28,.23),vec3(1.,.76,.39),b);
    kolor=mix(cold,warm,smoothstep(-.52,.74,x+.32*sin(Z+f*.5)))*energy;
    kolor+=vec3(.38,.62,1.)*(2.3*szczyt(x*3.8)*pow(1.-d,5.)+l*.45);
    kolor*=smoothstep(.0,.09,d)*(1.-smoothstep(.82,1.,d));
    size=(.8+2.4*pow(b,5.)+crest*1.3)*(.63+d*.75);
    blask=step(.989,b)*step(.59,c);
  }else{
    float depth=fract(c+t*.035+lot*.6);
    x=(a-.5)*2.7+mx*depth*.32;
    y=(b-.5)*2.6+my*depth*.32+u.w*depth*.9;
    float r=length(vec2((x-2.*mx)*v.x,y+2.*my));
    float hover=szczyt(r*4.);
    vec2 p=vec2(x,y)*(1.+lot*1.6+depth*.12);
    x=p.x;y=p.y;
    blask=step(.978,depth);
    size=(.7+pow(depth,6.)*2.6+hover*3.2);
    kolor=mix(vec3(.5,.72,1.),vec3(1.,.68,.37),step(.76,hash(i+6.)))
        *(.28+.3*sin(9.*c+t*1.7)+.7*hover+.42*depth);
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
