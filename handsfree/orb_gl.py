"""The orb, rendered on the GPU with OpenGL shaders.

A fragment shader draws the glass sphere: flowing 3D-noise plasma with bright
ribbons, edge light, a specular highlight, a colour-cycling glow and a
pulse ring when you speak. A second program draws hundreds of point-sprite
sparks whose spiral paths are computed in the vertex shader, so they're
smooth and crisp at any frame rate.

Same interface as orb.Orb: render(dt, level) -> premultiplied RGBA float32.
"""
import math

import moderngl
import numpy as np

from .orb import PALETTES

# Per state: spin, flow, swirl, spread, spread_with_voice, sparks, sparks_with_voice
MOTION = {
    "listening":  (1.0, 1.0, 1.3, 0.22, 1.25, 0.30, 1.70),
    "processing": (3.0, 2.4, 5.5, 0.10, 0.00, 0.80, 0.00),
    "preview":    (0.4, 0.5, 0.7, 0.16, 0.00, 0.22, 0.00),
    "loading":    (1.6, 1.4, 3.5, 0.12, 0.00, 0.55, 0.00),
    "info":       (0.6, 0.7, 0.9, 0.15, 0.00, 0.28, 0.00),
    "error":      (0.6, 0.7, 0.9, 0.15, 0.00, 0.28, 0.00),
}
SPARKS = 480

NOISE = """
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){  // simplex noise, Ashima Arts / Stefan Gustavson (MIT)
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
uniform vec3 uC0; uniform vec3 uC1; uniform vec3 uC2; uniform vec3 uC3;
vec3 pal(float x){  // smooth cyclic blend through the four state colours
  x=fract(x)*4.0; float f=smoothstep(0.0,1.0,fract(x));
  if(x<1.0) return mix(uC0,uC1,f);
  if(x<2.0) return mix(uC1,uC2,f);
  if(x<3.0) return mix(uC2,uC3,f);
  return mix(uC3,uC0,f);
}
"""

ORB_VS = """
#version 330
in vec2 aPos;
void main(){ gl_Position = vec4(aPos, 0.0, 1.0); }
"""

ORB_FS = """
#version 330
uniform vec2 uRes; uniform float uTime; uniform float uLevel; uniform float uRadius;
uniform float uSpinT; uniform float uFlowT;
out vec4 fragColor;
""" + NOISE + """
void main(){
  vec2 uv = (gl_FragCoord.xy / uRes) * 2.0 - 1.0;
  float px = 2.0 / uRes.x, lv = uLevel, t = uTime;
  float r = uRadius * (1.0 + 0.14*lv + 0.018*sin(t*2.1));
  float d = length(uv);
  float ang = atan(uv.y, uv.x) / 6.2831853;

  vec3 col = vec3(0.0);
  float ain = smoothstep(r + px*0.8, r - px*0.8, d);   // analytic anti-aliased edge
  if (d < r + px) {
    vec2 q = uv / r; float z = sqrt(max(0.0, 1.0 - dot(q,q)));
    vec3 n = vec3(q, z);
    float a = uSpinT * 0.35; mat2 R = mat2(cos(a), -sin(a), sin(a), cos(a));
    vec3 p = vec3(R * n.xy, n.z);
    // Soft, slowly flowing colour fields.
    float f = snoise(p*0.9 + vec3(0.0, 0.0, uFlowT*0.20));
    float h = snoise(p*1.4 + vec3(3.1, 0.0, uFlowT*0.27));
    vec2 dir = vec2(cos(uSpinT*0.2), sin(uSpinT*0.2));
    float gpos = dot(q, dir) * 0.5 + 0.5;            // smooth gradient that slowly rotates
    vec3 base = pal(gpos*0.45 + f*0.10 + h*0.05 + t*0.03);
    vec3 c = base * (0.24 + 0.12*f + 0.26*(1.0 - dot(q,q)));
    // Three luminous strands weaving through the sphere, Siri-style.
    for (int i = 0; i < 3; i++) {
      float fi = float(i);
      float sa = fi*2.1 + uSpinT*0.25*(fi + 1.0)*(mod(fi, 2.0)*2.0 - 1.0);
      vec2 s2 = mat2(cos(sa), -sin(sa), sin(sa), cos(sa)) * q;
      float amp = (0.16 + 0.42*lv) * (0.6 + 0.4*sin(uFlowT*0.9 + fi*1.7));
      float y = amp * sin(s2.x*(2.2 + fi*0.7) + uFlowT*(1.2 + 0.4*fi) + fi*2.0) * (1.0 - 0.6*s2.x*s2.x)
              + 0.07 * snoise(vec3(s2*1.6, uFlowT*0.5 + fi*7.0));
      float dd = abs(s2.y - y);
      float taper = smoothstep(1.0, 0.25, abs(s2.x));  // ribbons fade out before the rim
      float w = 0.05 + 0.03*sin(s2.x*3.0 + uFlowT*1.3 + fi*2.0) + 0.03*lv;  // silk: width breathes along its length
      float ribbon = exp(-dd*dd / (w*w));
      float line = exp(-dd*dd / (0.0005 + 0.001*lv));
      float glo = exp(-dd / (0.10 + 0.08*lv));
      vec3 sc = pal(fi*0.333 + t*0.04) * 1.25;
      c += sc * (glo*(0.30 + 0.5*lv) + ribbon*(0.55 + 0.6*lv)) * taper
         + mix(sc, vec3(1.0), 0.2) * line * (0.40 + 0.7*lv) * taper;
    }
    float fres = pow(1.0 - z, 2.4);
    c += pal(ang + t*0.05) * fres * (1.0 + 0.8*lv);                  // edge light
    c += mix(base, vec3(1.0), 0.5) * exp(-dot(q,q)*5.0) * lv * 0.9;  // core flares when you speak
    vec3 L = normalize(vec3(-0.45, 0.55, 0.7));
    float nl = max(dot(n, L), 0.0);
    c += vec3(pow(nl, 56.0)*0.95 + pow(nl, 7.0)*0.07);               // glass highlight
    c += pal(ang - t*0.08) * smoothstep(r - px*2.8, r - px*0.4, d) * 0.55;  // crisp rim line
    col = 1.0 - exp(-c * 1.3);
  }
  // Outer glow: two falloffs, colours sweep around the orb.
  float od = max(d - r, 0.0);
  float g = exp(-od / (0.05 + 0.08*lv)) * (0.55 + 0.7*lv) + exp(-od / (0.17 + 0.15*lv)) * (0.10 + 0.25*lv);
  g *= smoothstep(1.0, 0.55, d);
  float ph = fract(t * 0.75);
  float ring = exp(-pow((d - r*(1.12 + 0.35*ph)) / (px*2.0 + 0.008), 2.0)) * lv * (1.0 - ph) * 0.9;
  vec3 glow = pal(ang + t*0.06) * (g + ring);
  float ga = clamp((g + ring) * 0.75, 0.0, 1.0);
  fragColor = vec4(col*ain + glow*(1.0 - ain), ain + ga*(1.0 - ain));
}
"""

SPARK_VS = """
#version 330
in vec4 aSeed; in float aCol;
uniform float uTime; uniform float uLevel; uniform float uRadius; uniform float uSpinT;
uniform float uSwirl; uniform float uSpread; uniform float uAmount; uniform float uScale;
out vec3 vCol; out float vA;
""" + NOISE + """
void main(){
  float life = 1.1 + aSeed.z * 1.9;
  float k = uTime / life + aSeed.y;
  float age = fract(k), cyc = floor(k);
  float a0 = aSeed.x * 6.2831853 + cyc * 2.39996;      // new direction each life (golden angle)
  float r = uRadius * (1.0 + 0.14*uLevel);
  float dist = r * (0.97 + age * uSpread * (0.45 + 0.9*aSeed.w));
  float ang = a0 + age * uSwirl * (0.5 + aSeed.w) + uSpinT * 0.15;
  vec2 pos = vec2(cos(ang), sin(ang)) * dist;
  pos += 0.012 * vec2(sin(uTime*3.1 + aSeed.x*40.0), cos(uTime*2.7 + aSeed.y*30.0));
  gl_Position = vec4(pos, 0.0, 1.0);
  float fade = smoothstep(0.0, 0.1, age) * (1.0 - smoothstep(0.5, 1.0, age));
  float twinkle = 0.7 + 0.3 * sin(uTime*11.0 + aSeed.x*97.0);
  vA = fade * twinkle * uAmount * (0.35 + 0.65*aSeed.w);
  gl_PointSize = uScale * (1.4 + 3.0*aSeed.w) * (1.0 - 0.35*age);
  vCol = pal(aCol + uTime*0.05);
}
"""

SPARK_FS = """
#version 330
in vec3 vCol; in float vA;
out vec4 fragColor;
void main(){
  vec2 c = gl_PointCoord * 2.0 - 1.0; float d2 = dot(c, c);
  if (d2 > 1.0) discard;
  float core = exp(-d2 * 12.0), halo = exp(-d2 * 3.0) * 0.4;
  float a = (core + halo) * vA;
  fragColor = vec4(mix(vCol, vec3(1.0), core*0.65) * a, a * 0.5);  // premultiplied, near-additive
}
"""


class GLOrb:
    def __init__(self, size, scale=1.0):
        self.n = n = int(size)
        self.scale = scale
        self.ctx = moderngl.create_standalone_context()
        self.fbo = self.ctx.simple_framebuffer((n, n), components=4)
        self.orb = self.ctx.program(vertex_shader=ORB_VS, fragment_shader=ORB_FS)
        quad = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4")
        self.quad = self.ctx.vertex_array(self.orb, [(self.ctx.buffer(quad), "2f", "aPos")])
        self.spark = self.ctx.program(vertex_shader=SPARK_VS, fragment_shader=SPARK_FS)
        rng = np.random.default_rng(11)
        seeds = rng.random((SPARKS, 4), dtype=np.float32)
        cols = rng.random(SPARKS, dtype=np.float32)
        self.sparks = self.ctx.vertex_array(self.spark, [
            (self.ctx.buffer(seeds.tobytes()), "4f", "aSeed"),
            (self.ctx.buffer(cols.tobytes()), "1f", "aCol"),
        ])
        self.ctx.enable(moderngl.BLEND | moderngl.PROGRAM_POINT_SIZE)
        self.ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA

        self.t = 0.0
        self.spin_t = 0.0
        self.flow_t = 0.0
        self.level = 0.0
        self.state = "listening"
        self.palette = np.array(PALETTES["listening"], np.float32)
        self.motion = np.array(MOTION["listening"], np.float32)
        self.radius = 0.36

    def set_state(self, state):
        self.state = state if state in MOTION else "info"

    def _set(self, prog, name, value):
        if name in prog:
            prog[name].value = value

    def render(self, dt, level):
        dt = min(max(dt, 0.0), 0.05)
        k = 0.45 if level > self.level else 0.10
        self.level += (level - self.level) * k
        ease = 1 - math.exp(-dt * 5)
        self.palette += (np.array(PALETTES[self.state], np.float32) - self.palette) * ease
        self.motion += (np.array(MOTION[self.state], np.float32) - self.motion) * ease
        spin, flow, swirl, spread, spread_lv, amount, amount_lv = self.motion
        lv = self.level
        # Accumulate phases so changing speed never makes the pattern jump.
        self.t += dt
        self.spin_t += dt * spin * (1 + 0.8 * lv)
        self.flow_t += dt * flow * (1 + 1.5 * lv)

        common = {"uTime": self.t, "uLevel": lv, "uRadius": self.radius, "uSpinT": self.spin_t,
                  "uC0": tuple(self.palette[0]), "uC1": tuple(self.palette[1]),
                  "uC2": tuple(self.palette[2]), "uC3": tuple(self.palette[3])}
        # Several orbs (overlay, tray icons) each have their own GL context:
        # make ours current for this frame, or we'd draw into someone else's.
        with self.ctx:
            return self._draw(common, swirl, spread + spread_lv * lv, amount + amount_lv * lv)

    def _draw(self, common, swirl, spread, amount):
        self.fbo.use()
        self.fbo.clear(0, 0, 0, 0)
        for name, v in {**common, "uRes": (self.n, self.n), "uFlowT": self.flow_t}.items():
            self._set(self.orb, name, v)
        self.quad.render(moderngl.TRIANGLE_STRIP)
        for name, v in {**common, "uSwirl": swirl, "uSpread": spread,
                        "uAmount": amount, "uScale": self.scale}.items():
            self._set(self.spark, name, v)
        self.sparks.render(moderngl.POINTS)

        raw = self.fbo.read(components=4, dtype="f1")
        img = np.frombuffer(raw, np.uint8).reshape(self.n, self.n, 4)[::-1]
        return img.astype(np.float32) * (1 / 255.0)


def still(state="listening", size=256, level=0.35, t=2.0, crop=0.62, scale=None):
    """A single crisp frame of the GPU orb as a PIL RGBA image."""
    from PIL import Image

    render = int(size / crop)
    orb = GLOrb(render, scale=scale if scale is not None else max(1.0, render / 140))
    orb.set_state(state)
    orb.palette[:] = np.array(PALETTES[orb.state], np.float32)
    orb.motion[:] = np.array(MOTION[orb.state], np.float32)
    orb.level = level
    steps = max(1, int(t * 60))
    for _ in range(steps):
        out = orb.render(1 / 60, level)
    a = out[..., 3:4]
    rgb = np.where(a > 1e-4, out[..., :3] / np.maximum(a, 1e-4), 0)
    img = np.concatenate([np.clip(rgb, 0, 1), a], axis=-1)
    m = (render - size) // 2
    im = Image.fromarray((img * 255 + 0.5).astype(np.uint8), "RGBA").crop((m, m, m + size, m + size))
    orb.ctx.release()
    return im
