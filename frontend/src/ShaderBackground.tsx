import { useEffect, useRef } from 'react';

export function ShaderBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;

    let rafId = 0;

    const syncSize = () => {
      const w = canvas.clientWidth || window.innerWidth || 1280;
      const h = canvas.clientHeight || window.innerHeight || 720;
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    };

    const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(syncSize) : null;
    observer?.observe(canvas);
    syncSize();

    const gl = canvas.getContext('webgl') || (canvas.getContext('experimental-webgl') as WebGLRenderingContext | null);
    if (!gl) {
      return () => { observer?.disconnect(); };
    }

    const vsSource = `
      attribute vec2 a_position;
      varying vec2 v_texCoord;
      void main() {
        v_texCoord = a_position * 0.5 + 0.5;
        gl_Position = vec4(a_position, 0.0, 1.0);
      }
    `;

    const fsSource = `
      precision highp float;
      uniform float u_time;
      uniform vec2 u_resolution;
      varying vec2 v_texCoord;

      vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
      vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
      vec3 permute(vec3 x) { return mod289(((x * 34.0) + 1.0) * x); }

      float snoise(vec2 v) {
        const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
        vec2 i = floor(v + dot(v, C.yy));
        vec2 x0 = v - i + dot(i, C.xx);
        vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
        vec4 x12 = x0.xyxy + C.xxzz;
        x12.xy -= i1;
        i = mod289(i);
        vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
        vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
        m = m * m;
        m = m * m;
        vec3 x = 2.0 * fract(p * C.www) - 1.0;
        vec3 h = abs(x) - 0.5;
        vec3 ox = floor(x + 0.5);
        vec3 a0 = x - ox;
        m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
        vec3 g;
        g.x = a0.x * x0.x + h.x * x0.y;
        g.yz = a0.yz * x12.xz + h.yz * x12.yw;
        return 130.0 * dot(m, g);
      }

      float rippleRing(vec2 p, vec2 origin, float speed, float freq, float decay, float tOffset) {
        float d = length(p - origin);
        float t = u_time * speed + tOffset;
        float wave = sin((d * freq) - t);
        float envelope = exp(-d * decay) * smoothstep(0.0, 0.25, d);
        return wave * envelope;
      }

      void main() {
        vec2 uv = gl_FragCoord.xy / u_resolution.xy;
        vec2 aspectUV = uv;
        aspectUV.x *= u_resolution.x / max(u_resolution.y, 1.0);

        vec2 center = vec2(0.5 * (u_resolution.x / max(u_resolution.y, 1.0)), 0.5);

        float r1 = rippleRing(aspectUV, center, 1.15, 13.0, 1.1, 0.0);
        float r2 = rippleRing(aspectUV, center, 0.8, 8.5, 0.75, 3.1415);
        float r3 = rippleRing(aspectUV, center + vec2(0.35, 0.22), 0.95, 11.0, 2.0, 1.5) * 0.4;
        float r4 = rippleRing(aspectUV, center + vec2(-0.4, -0.28), 0.75, 10.0, 1.8, 4.2) * 0.3;

        float totalRipples = r1 * 0.55 + r2 * 0.4 + r3 + r4;
        float fluidNoise = snoise(aspectUV * 1.6 + vec2(u_time * 0.06, u_time * 0.04)) * 0.07;
        float heightField = totalRipples + fluidNoise;

        vec3 colWhite = vec3(0.985, 0.992, 1.0);
        vec3 colPowderBlue = vec3(0.725, 0.827, 0.918);
        vec3 colCerulean = vec3(0.537, 0.710, 0.863);
        vec3 colCherry = vec3(0.824, 0.016, 0.176);

        float waveIntensity = smoothstep(-0.35, 0.55, heightField);
        vec3 rippleColor = mix(colPowderBlue, colCerulean, smoothstep(0.2, 0.75, heightField));
        vec3 color = mix(colWhite, rippleColor, waveIntensity * 0.75);

        float sharpRing = smoothstep(0.45, 0.95, sin((length(aspectUV - center) * 15.0) - u_time * 1.1 + heightField * 1.6));
        color = mix(color, colCerulean, sharpRing * 0.28 * exp(-length(aspectUV - center) * 0.7));

        float centerDist = length(aspectUV - center);
        float centerHalo = smoothstep(0.65, 0.0, centerDist) * (0.5 + 0.5 * sin(u_time * 1.2));
        color = mix(color, colCherry, centerHalo * 0.025);

        gl_FragColor = vec4(color, 1.0);
      }
    `;

    const compileShader = (type: number, source: string) => {
      const shader = gl.createShader(type);
      if (!shader) return null;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      return shader;
    };

    const vs = compileShader(gl.VERTEX_SHADER, vsSource);
    const fs = compileShader(gl.FRAGMENT_SHADER, fsSource);
    const prog = gl.createProgram();
    if (!vs || !fs || !prog) {
      return () => { observer?.disconnect(); };
    }

    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    gl.useProgram(prog);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);

    const pos = gl.getAttribLocation(prog, 'a_position');
    gl.enableVertexAttribArray(pos);
    gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);

    const uTime = gl.getUniformLocation(prog, 'u_time');
    const uRes = gl.getUniformLocation(prog, 'u_resolution');

    const render = (t: number) => {
      if (!observer) syncSize();
      gl.viewport(0, 0, canvas.width, canvas.height);
      if (uTime) gl.uniform1f(uTime, t * 0.001);
      if (uRes) gl.uniform2f(uRes, canvas.width, canvas.height);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      rafId = window.requestAnimationFrame(render);
    };

    rafId = window.requestAnimationFrame(render);

    return () => {
      window.cancelAnimationFrame(rafId);
      observer?.disconnect();
    };
  }, []);

  return (
    <div className="shader-bg" aria-hidden="true">
      <canvas ref={canvasRef} className="shader-canvas" />
      <div className="ambient-circles">
        <div className="radar-pulse-ring" />
        <div className="radar-pulse-ring" />
        <div className="radar-pulse-ring" />
        <div className="concentric-circle c-420" />
        <div className="concentric-circle c-680" />
        <div className="concentric-circle c-960" />
        <div className="concentric-circle c-1280" />
        <div className="concentric-circle c-1640" />
      </div>
      <div className="aurora-mesh">
        <div className="aurora-blob-1" />
        <div className="aurora-blob-2" />
        <div className="aurora-blob-3" />
      </div>
    </div>
  );
}

