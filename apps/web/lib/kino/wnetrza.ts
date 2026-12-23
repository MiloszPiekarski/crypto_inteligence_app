import { arkusze, pokoje } from "./pokoje";

// Zestaw dla jednego pokoju: tylna ściana, podłoga, trzech operatorów.
// Lokalny układ kartezjański, y w górę, z w stronę widza. Kamera ortograficzna.
const vs = `#version 300 es
precision highp float;
layout(location=0) in vec3 pos;
layout(location=1) in vec3 norm;
layout(location=2) in vec3 param;
uniform vec4 rzut;
uniform vec4 czas;
uniform vec3 neon;
uniform vec2 kafel;
out vec3 N;
out vec2 uv;
out vec3 kolor;
flat out float material;
mat2 rot(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
void main(){
 float t=czas.x, id=czas.y, agent=param.x, part=param.y;
 material=param.z;
 vec3 p=pos;
 N=norm;
 kolor=neon;
 uv=vec2(0.);
 if(agent<0.){
   uv=(kafel+mix(vec2(.007),vec2(.993),norm.xy))*.5;
 }else{
   float f=t*(.82+.09*agent)+agent*2.07+id*2.3;
   float speed=smoothstep(.08,.65,abs(cos(f)));
   float step1=sin(f*11.)*speed;
   float walk=clamp(sin(f)*1.16,-1.,1.);
   float yaw=-.98*cos(f)+.22*sin(f*2.);
   // Przy konsoli robot zatrzymuje się, obraca i sięga do monitora.
   float work=(1.-speed)*smoothstep(.15,.7,sin(f));
   yaw+=work*2.72;
   if(part==1. || part==2.){
     float d=step1*(part==1.?1.:-1.);
     p.z+=.081*d;
     p.y+=max(0.,d)*.062;
   }else if(part==3.||part==4.){
     float a=.75*step1*(part==3.?-1.:1.)+work*(1.48+.32*sin(t*9.+agent));
     p.yz=rot(-a)*(p.yz-vec2(.29,0.))+vec2(.29,0.);
     N.yz=rot(-a)*N.yz;
   }else if(part==5.){
     if(material==4.)p.y=.45+(p.y-.45)*smoothstep(.0,.09,abs(sin(f*1.22)));
     float look=sin(f*2.5)*.31+czas.w*.5;
     p.xz=rot(look)*p.xz;
     N.xz=rot(look)*N.xz;
   }
   if(material!=5.){
     p.y+=.022*abs(step1)+.007*sin(f*4.);
     p.xz=rot(yaw)*p.xz; N.xz=rot(yaw)*N.xz;
   }
   p.x+=.94*(agent-1.)+.29*walk;
   p.z+=.19+.25*mod(agent,2.)+.22*cos(f)-.38*work;
   kolor=agent==1.?neon:agent==0.?vec3(.98,.99,1.):vec3(1.,.48,.095);
 }
 // Wznoszenie kamery odsłania głębię podłogi i skraca ściany.
 float s=.4+.18*czas.z;
 vec2 q=vec2(p.x,p.y*sqrt(1.-s*s)-p.z*s-.46);
 q.y*=1.-.13*czas.z;
 gl_Position=vec4(rzut.xy+q*rzut.zw,-.32*p.z-.12*p.y,1.);
}`;
const fs = `#version 300 es
precision highp float;
uniform sampler2D atlas;
uniform vec4 czas;
uniform vec2 kafel;
uniform vec3 neon;
in vec3 N;
in vec2 uv;
in vec3 kolor;
flat in float material;
out vec4 pixel;
void main(){
 float t=czas.x, id=czas.y;
 vec3 c;
 float alpha=1.;
 if(material==0.){
    vec2 st=uv*2.-kafel;
    c=texture(atlas,uv).rgb;
    vec2 d=(st-vec2(.5,.287))*vec2(1.5,1.);
    float r=length(d);
    float sweep=fract(.18*t+.21*id);
    float scan=exp(-abs(st.x-sweep)*56.);
    float pulse=.5+.5*sin(4.*t+floor(st.x*36.)*64.);
    float screen=step(.12,st.x)*step(st.x,.88)*step(.08,st.y)*step(st.y,.51);
    c+=neon*screen*(.22*scan+.15*pulse*step(.43,st.y))*smoothstep(.12,.5,length(c));
    if(id==2.||id==8.)c+=neon*.52*exp(-mod(atan(d.y,d.x)-t*1.9,6.283)*3.)*step(r,.2);
    if(id==0.||id==6.||id==11.){
      float a=t*1.45;
      for(int i=0;i<3;i++){
       vec2 k=d-vec2(.274*cos(a),.079*sin(a)-.052*cos(a));
       c+=neon*.00011/(.000055+dot(k,k));a+=2.094;
      }
    }
    if(id==9.)c+=neon*pow(.5+.5*sin(t*4.),4.)*.34*exp(-r*3.);
    if(st.y>.61)c+=neon*.045*sin(3.*t+st.x*17.)*exp(-abs(st.x-sweep)*4.);
    vec2 edge=min(st,1.-st);
    c*=.55+.45*smoothstep(.0,.058,min(edge.x,edge.y));
    c+=neon*.8*step(edge.y,.014)*step(.37,st.x)*step(st.x,.63);
 }else if(material==5.){
    c=vec3(.0);alpha=.68*max(0.,N.y);
 }else{
    vec3 n=normalize(N);
    vec3 view=vec3(0.,.4,.9165);
    vec3 h=reflect(-view,n);
    float rim=pow(1.-max(0.,dot(n,view)),3.);
    vec3 spec=vec3(1.,.94,.87)*smoothstep(.75,.94,h.y);
    spec+=vec3(.5,.78,1.)*pow(max(0.,dot(h,normalize(vec3(-.85,.12,.51)))),15.);
    spec+=vec3(1.,.54,.17)*pow(max(0.,dot(h,normalize(vec3(.9,.42,-.1)))),10.);
    vec3 base=material==1.?kolor:material==2.?vec3(.085,.117,.16):vec3(.013,.023,.037);
    c=base*(.32+.57*max(0.,dot(n,normalize(vec3(-.42,.65,.62))))+.23*n.y);
    c+=spec*(material==3.?.27:.72)+rim*(.28+.4*neon)+neon*.27*max(0.,-n.z);
    if(material==4.)c=neon+.55;
 }
 pixel=vec4(c*alpha,alpha);
}`;

function siatka(mala = false) {
  const v: number[] = [];
  const indeksy: number[] = [];
  const point = (x: number, y: number, z: number, u: number, w: number) =>
    v.push(x, y, z, u, w, 0, -1, 0, 0);
  for (const wall of [true, false]) {
    for (const [a, b] of [
      [0, 0],
      [0, 1],
      [1, 1],
      [1, 1],
      [1, 0],
      [0, 0],
    ] as const)
      point(
        3 * a - 1.5,
        wall ? (1 - b) * 1.31 : 0,
        wall ? -0.65 : 2 * b - 0.65,
        a,
        wall ? b * 0.6 : 0.6 + 0.4 * b,
      );
  }
  for (const i of [0, 1, 2]) {
    function el(
      part: number,
      mat: number,
      x: number,
      y: number,
      z: number,
      w: number,
      h: number,
      d: number,
      round = 1,
    ) {
      const segments = mala ? (part === 5 ? 8 : 6) : part === 5 ? 16 : 10,
        rows = segments / 2;
      const pow = (a: number) => Math.sign(a) * Math.abs(a) ** round;
      const vertex = (a: number, b: number) => {
        const u = (a * Math.PI * 2) / segments,
          l = (b * Math.PI) / rows - Math.PI / 2;
        const nx = Math.cos(l) * Math.cos(u),
          ny = Math.sin(l),
          nz = Math.cos(l) * Math.sin(u);
        v.push(x + w * pow(nx), y + h * pow(ny), z + d * pow(nz), nx, ny, nz, i, part, mat);
      };
      const base = v.length / 9;
      for (let a = 0; a < segments; a++) {
        for (let b = 0; b <= rows; b++) {
          vertex(a, b);
          if (b === rows) continue;
          const x = base + a * (rows + 1) + b,
            y = base + ((a + 1) % segments) * (rows + 1) + b;
          indeksy.push(x, y, x + 1, x + 1, y, y + 1);
        }
      }
    }
    el(0, 5, 0, 0.003, 0, 0.31, 0.001, 0.29);
    el(0, 2, 0, 0.224, 0, 0.124, 0.138, 0.098, 0.64);
    el(0, 1, 0, 0.247, 0.014, 0.13, 0.095, 0.099, 0.68);
    el(0, 3, 0, 0.25, 0.11, 0.061, 0.045, 0.012, 0.56);
    el(0, 4, 0, 0.25, 0.122, 0.032, 0.009, 0.006);
    el(5, 1, 0, 0.45, 0, 0.2, 0.154, 0.154, 0.61);
    el(5, 3, 0, 0.447, 0.059, 0.185, 0.123, 0.126, 0.62);
    for (const side of [-1, 1]) {
      const j = side < 0 ? 1 : 2;
      el(5, 4, 0.064 * side, 0.45, 0.182, 0.018, 0.046, 0.008, 0.85);
      el(5, 2, 0.2 * side, 0.45, 0, 0.023, 0.062, 0.059);
      el(5, 4, 0.22 * side, 0.45, 0, 0.006, 0.032, 0.031);
      el(j, 2, 0.073 * side, 0.103, 0, 0.044, 0.088, 0.046);
      el(j, 1, 0.076 * side, 0.05, 0.019, 0.065, 0.051, 0.089, 0.68);
      el(j + 2, 2, 0.151 * side, 0.271, 0, 0.037, 0.05, 0.044);
      el(j + 2, 1, 0.167 * side, 0.209, 0, 0.046, 0.076, 0.053, 0.86);
      el(j + 2, 2, 0.165 * side, 0.143, 0.007, 0.035, 0.032, 0.037);
    }
  }
  return {
    v: new Float32Array(v),
    idx: new Uint16Array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, ...indeksy]),
  };
}

export function renderer(canvas: HTMLCanvasElement) {
  const g = canvas.getContext("webgl2", {
    antialias: true,
    alpha: true,
    powerPreference: "low-power",
  });
  if (!g) return;
  const program = g.createProgram();
  if (!program) return;
  for (const [type, source] of [
    [g.VERTEX_SHADER, vs],
    [g.FRAGMENT_SHADER, fs],
  ] as const) {
    const shader = g.createShader(type);
    if (!shader) continue;
    g.shaderSource(shader, source);
    g.compileShader(shader);
    g.attachShader(program, shader);
    g.deleteShader(shader);
  }
  g.linkProgram(program);
  if (!g.getProgramParameter(program, g.LINK_STATUS)) {
    g.deleteProgram(program);
    return;
  }
  // biome-ignore lint/correctness/useHookAtTopLevel: metoda WebGL
  g.useProgram(program);
  const modele = [false, true].map((mala) => {
    const buf = g.createBuffer(),
      ibo = g.createBuffer(),
      vao = g.createVertexArray();
    const { v, idx } = siatka(mala);
    g.bindVertexArray(vao);
    g.bindBuffer(g.ARRAY_BUFFER, buf);
    g.bufferData(g.ARRAY_BUFFER, v, g.STATIC_DRAW);
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ibo);
    g.bufferData(g.ELEMENT_ARRAY_BUFFER, idx, g.STATIC_DRAW);
    for (let i = 0; i < 3; i++) {
      g.enableVertexAttribArray(i);
      g.vertexAttribPointer(i, 3, g.FLOAT, false, 36, 12 * i);
    }
    return { buf, ibo, vao, count: idx.length };
  });
  g.enable(g.DEPTH_TEST);
  g.enable(g.BLEND);
  g.blendFunc(g.ONE, g.ONE_MINUS_SRC_ALPHA);
  const [rzut, czas, neon, kafel] = (["rzut", "czas", "neon", "kafel"] as const).map((name) =>
    g.getUniformLocation(program, name),
  ) as [WebGLUniformLocation, WebGLUniformLocation, WebGLUniformLocation, WebGLUniformLocation];
  const tex = arkusze.map(() => g.createTexture());
  let dead = false;
  const loaded = new Set<number>(),
    asked = new Set<number>();
  const colors = pokoje.map(([, , s]) =>
    [1, 3, 5].map((n) => Number.parseInt(s.slice(n, n + 2), 16) / 255),
  );
  function load(i: number) {
    if (asked.has(i)) return;
    asked.add(i);
    const img = new Image();
    img.onload = () => {
      if (dead) return;
      g?.bindTexture(g.TEXTURE_2D, tex[i] ?? null);
      g?.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, img);
      g?.generateMipmap(g.TEXTURE_2D);
      loaded.add(i);
    };
    img.src = arkusze[i] ?? "";
  }
  return {
    load,
    ready: (i: number) => loaded.has(i),
    draw(w: number, h: number, t: number, tilt: number, mouse: number, rooms: number[][]) {
      const dpr = Math.min(devicePixelRatio, 1.7, 1500 / w, 1080 / h);
      const width = Math.round(w * dpr),
        height = Math.round(h * dpr);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      g.viewport(0, 0, width, height);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      for (const [i = 0, x = 0, y = 0, s = 0] of rooms) {
        if (x + s * 0.5 < 0 || y + s * 0.39 < 0 || x - s * 0.5 > w || y - s * 0.39 > h) continue;
        const sheet = Math.floor(i / 4);
        load(sheet);
        if (!loaded.has(sheet)) continue;
        g.bindTexture(g.TEXTURE_2D, tex[sheet] ?? null);
        g.uniform4f(rzut, (x * 2) / w - 1, 1 - (y * 2) / h, (s * 2) / (3 * w), (s * 2) / (3 * h));
        g.uniform4f(czas, t, i, tilt, mouse);
        g.uniform3fv(neon, colors[i] ?? [1, 1, 1]);
        g.uniform2f(kafel, i % 2, Math.floor((i % 4) / 2));
        const model = modele[rooms.length > 1 && s < 440 ? 1 : 0];
        if (!model) continue;
        g.bindVertexArray(model.vao);
        g.drawElements(g.TRIANGLES, model.count, g.UNSIGNED_SHORT, 0);
      }
    },
    destroy() {
      dead = true;
      for (const m of modele) {
        g.deleteVertexArray(m.vao);
        g.deleteBuffer(m.buf);
        g.deleteBuffer(m.ibo);
      }
      g.deleteProgram(program);
      for (const tx of tex) g.deleteTexture(tx);
    },
  };
}
