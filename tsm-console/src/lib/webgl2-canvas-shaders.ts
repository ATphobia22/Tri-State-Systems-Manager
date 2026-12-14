/**
 * webgl2-canvas-shaders.ts — HTML5 <canvas> WebGL2 Context Abstraction Layer
 * with custom GLSL ES 3.00 Vertex & Fragment Shaders for NAVD88 terrain/WSE
 * flood surfaces and LOD4 GML-ID extruded textured buildings.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

import type { Lod4ExtrudedMesh } from './cartographic-lod4-hlod.ts';

export const LOD4_BUILDING_VERTEX_SHADER = `#version 300 es
precision highp float;

layout(location = 0) in vec3 a_position;
layout(location = 1) in vec3 a_normal;
layout(location = 2) in vec2 a_uv;

uniform mat4 u_modelViewProj;
uniform float u_wseElevM;

out vec3 v_worldPos;
out vec3 v_normal;
out vec2 v_uv;
out float v_floodDepthM;

void main() {
  v_worldPos = a_position;
  v_normal = normalize(a_normal);
  v_uv = a_uv;
  v_floodDepthM = u_wseElevM - a_position.z;
  gl_Position = u_modelViewProj * vec4(a_position, 1.0);
}
`;

export const LOD4_BUILDING_FRAGMENT_SHADER = `#version 300 es
precision highp float;

in vec3 v_worldPos;
in vec3 v_normal;
in vec2 v_uv;
in float v_floodDepthM;

uniform vec3 u_sunDir;
uniform float u_timeSec;
uniform float u_freeboardFt;

out vec4 outColor;

void main() {
  vec3 n = normalize(v_normal);
  vec3 l = normalize(u_sunDir);
  float ndotl = max(dot(n, l), 0.15);

  // Procedural masonry + window bay facade pattern on vertical walls
  float isRoof = step(0.45, abs(n.z));
  float bayX = fract(v_uv.x * 2.0);
  float bayY = fract(v_uv.y * 1.5);
  float windowMask = step(0.22, bayX) * step(bayX, 0.78) * step(0.28, bayY) * step(bayY, 0.82) * (1.0 - isRoof);

  vec3 wallBase = mix(vec3(0.76, 0.71, 0.64), vec3(0.18, 0.34, 0.48), windowMask);
  vec3 roofBase = vec3(0.32, 0.36, 0.41);
  vec3 baseColor = mix(wallBase, roofBase, isRoof);

  // Freeboard risk highlight when flood water approaches or submerges LAG
  float submerged = smoothstep(-0.15, 0.25, v_floodDepthM);
  float pulse = 0.5 + 0.5 * sin(u_timeSec * 2.5 + v_worldPos.x * 0.4);
  vec3 hazardTint = u_freeboardFt < 0.0
    ? vec3(0.92, 0.24, 0.20)
    : vec3(0.08, 0.58, 0.82);

  vec3 lit = baseColor * (0.35 + 0.65 * ndotl);
  vec3 finalColor = mix(lit, hazardTint * (0.75 + 0.25 * pulse), submerged * 0.62);
  outColor = vec4(finalColor, 1.0);
}
`;

export const WSE_WATER_VERTEX_SHADER = `#version 300 es
precision highp float;

layout(location = 0) in vec3 a_position;
uniform mat4 u_modelViewProj;
uniform float u_timeSec;

out vec3 v_worldPos;

void main() {
  vec3 displaced = a_position;
  displaced.z += 0.04 * sin(a_position.x * 0.45 + u_timeSec * 1.8)
               + 0.03 * cos(a_position.y * 0.52 - u_timeSec * 1.4);
  v_worldPos = displaced;
  gl_Position = u_modelViewProj * vec4(displaced, 1.0);
}
`;

export const WSE_WATER_FRAGMENT_SHADER = `#version 300 es
precision highp float;

in vec3 v_worldPos;
uniform float u_timeSec;
uniform vec3 u_cameraPos;

out vec4 outColor;

void main() {
  vec3 viewDir = normalize(u_cameraPos - v_worldPos);
  float wave = sin(v_worldPos.x * 1.1 + u_timeSec * 2.1) * cos(v_worldPos.y * 1.3 - u_timeSec * 1.7);
  vec3 normal = normalize(vec3(wave * 0.08, -wave * 0.08, 1.0));
  float fresnel = pow(1.0 - max(dot(normal, viewDir), 0.0), 3.0);
  vec3 deepWater = vec3(0.04, 0.24, 0.38);
  vec3 skyReflect = vec3(0.42, 0.74, 0.92);
  vec3 color = mix(deepWater, skyReflect, clamp(0.25 + fresnel * 0.75, 0.0, 1.0));
  outColor = vec4(color, 0.72);
}
`;

export interface WebGL2ShaderUniforms {
  readonly wseElevM: number;
  readonly freeboardFt: number;
  readonly timeSec: number;
  readonly azimuthRad?: number;
}

function createPerspectiveProj(aspect: number, fovYRad = Math.PI / 4, near = 0.5, far = 500): Float32Array {
  const f = 1 / Math.tan(fovYRad * 0.5);
  const nf = 1 / (near - far);
  return new Float32Array([
    f / aspect, 0, 0, 0,
    0, f, 0, 0,
    0, 0, (far + near) * nf, -1,
    0, 0, 2 * far * near * nf, 0,
  ]);
}

function createLookAt(eye: [number, number, number], target: [number, number, number], up: [number, number, number]): Float32Array {
  let zx = eye[0] - target[0];
  let zy = eye[1] - target[1];
  let zz = eye[2] - target[2];
  let len = Math.hypot(zx, zy, zz) || 1;
  zx /= len; zy /= len; zz /= len;

  let xx = up[1] * zz - up[2] * zy;
  let xy = up[2] * zx - up[0] * zz;
  let xz = up[0] * zy - up[1] * zx;
  len = Math.hypot(xx, xy, xz) || 1;
  xx /= len; xy /= len; xz /= len;

  const yx = zy * xz - zz * xy;
  const yy = zz * xx - zx * xz;
  const yz = zx * xy - zy * xx;

  return new Float32Array([
    xx, yx, zx, 0,
    xy, yy, zy, 0,
    xz, yz, zz, 0,
    -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
    -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
    -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
    1,
  ]);
}

function mulMat4(a: Float32Array, b: Float32Array): Float32Array {
  const out = new Float32Array(16);
  for (let col = 0; col < 4; col++) {
    for (let row = 0; row < 4; row++) {
      out[col * 4 + row] =
        a[row]! * b[col * 4]! +
        a[4 + row]! * b[col * 4 + 1]! +
        a[8 + row]! * b[col * 4 + 2]! +
        a[12 + row]! * b[col * 4 + 3]!;
    }
  }
  return out;
}

export class WebGL2CanvasEngine {
  readonly canvas: HTMLCanvasElement;
  readonly gl: WebGL2RenderingContext | null;
  private buildingProgram: WebGLProgram | null = null;
  private waterProgram: WebGLProgram | null = null;
  private buildingVao: WebGLVertexArrayObject | null = null;
  private waterVao: WebGLVertexArrayObject | null = null;
  private buildingIndexCount = 0;
  private disposed = false;

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.gl = canvas.getContext('webgl2', { antialias: true, alpha: true });
    if (this.gl) {
      this.initPrograms(this.gl);
    }
  }

  get isWebGL2Active(): boolean {
    return this.gl !== null && !this.disposed;
  }

  private compileProgram(gl: WebGL2RenderingContext, vsSrc: string, fsSrc: string): WebGLProgram | null {
    const vs = gl.createShader(gl.VERTEX_SHADER);
    const fs = gl.createShader(gl.FRAGMENT_SHADER);
    if (!vs || !fs) return null;
    gl.shaderSource(vs, vsSrc);
    gl.compileShader(vs);
    if (!gl.getShaderParameter(vs, gl.COMPILE_STATUS)) {
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      return null;
    }
    gl.shaderSource(fs, fsSrc);
    gl.compileShader(fs);
    if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) {
      gl.deleteShader(vs);
      gl.deleteShader(fs);
      return null;
    }
    const prog = gl.createProgram();
    if (!prog) return null;
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    gl.deleteShader(vs);
    gl.deleteShader(fs);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      gl.deleteProgram(prog);
      return null;
    }
    return prog;
  }

  private initPrograms(gl: WebGL2RenderingContext): void {
    this.buildingProgram = this.compileProgram(gl, LOD4_BUILDING_VERTEX_SHADER, LOD4_BUILDING_FRAGMENT_SHADER);
    this.waterProgram = this.compileProgram(gl, WSE_WATER_VERTEX_SHADER, WSE_WATER_FRAGMENT_SHADER);
    gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  }

  uploadLod4Mesh(mesh: Lod4ExtrudedMesh, waterPlaneElevM: number): void {
    const gl = this.gl;
    if (!gl || this.disposed) return;

    if (this.buildingVao) gl.deleteVertexArray(this.buildingVao);
    const vao = gl.createVertexArray();
    if (!vao) return;
    gl.bindVertexArray(vao);

    const bindAttrib = (loc: number, data: Float32Array, size: number): void => {
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
    };

    bindAttrib(0, mesh.positions, 3);
    bindAttrib(1, mesh.normals, 3);
    bindAttrib(2, mesh.uvs, 2);

    const idxBuf = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, idxBuf);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.indices, gl.STATIC_DRAW);
    gl.bindVertexArray(null);

    this.buildingVao = vao;
    this.buildingIndexCount = mesh.indices.length;

    // Upload water plane quad around building footprint
    if (this.waterVao) gl.deleteVertexArray(this.waterVao);
    const wVao = gl.createVertexArray();
    if (wVao) {
      gl.bindVertexArray(wVao);
      const quad = new Float32Array([
        -28, -28, waterPlaneElevM,
        28, -28, waterPlaneElevM,
        28, 28, waterPlaneElevM,
        -28, -28, waterPlaneElevM,
        28, 28, waterPlaneElevM,
        -28, 28, waterPlaneElevM,
      ]);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, quad, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      gl.bindVertexArray(null);
      this.waterVao = wVao;
    }
  }

  renderFrame(uniforms: WebGL2ShaderUniforms): void {
    const gl = this.gl;
    if (!gl || this.disposed) return;

    const width = Math.max(1, this.canvas.width);
    const height = Math.max(1, this.canvas.height);
    gl.viewport(0, 0, width, height);
    gl.clearColor(0.03, 0.07, 0.12, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    const az = uniforms.azimuthRad ?? uniforms.timeSec * 0.22;
    const eye: [number, number, number] = [Math.cos(az) * 32, Math.sin(az) * 32, 18];
    const proj = createPerspectiveProj(width / height);
    const view = createLookAt(eye, [0, 0, 3.5], [0, 0, 1]);
    const mvp = mulMat4(proj, view);

    if (this.buildingProgram && this.buildingVao && this.buildingIndexCount > 0) {
      gl.useProgram(this.buildingProgram);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.buildingProgram, 'u_modelViewProj'), false, mvp);
      gl.uniform1f(gl.getUniformLocation(this.buildingProgram, 'u_wseElevM'), uniforms.wseElevM);
      gl.uniform1f(gl.getUniformLocation(this.buildingProgram, 'u_timeSec'), uniforms.timeSec);
      gl.uniform1f(gl.getUniformLocation(this.buildingProgram, 'u_freeboardFt'), uniforms.freeboardFt);
      gl.uniform3f(gl.getUniformLocation(this.buildingProgram, 'u_sunDir'), 0.55, 0.35, 0.76);
      gl.bindVertexArray(this.buildingVao);
      gl.drawElements(gl.TRIANGLES, this.buildingIndexCount, gl.UNSIGNED_INT, 0);
      gl.bindVertexArray(null);
    }

    if (this.waterProgram && this.waterVao) {
      gl.useProgram(this.waterProgram);
      gl.uniformMatrix4fv(gl.getUniformLocation(this.waterProgram, 'u_modelViewProj'), false, mvp);
      gl.uniform1f(gl.getUniformLocation(this.waterProgram, 'u_timeSec'), uniforms.timeSec);
      gl.uniform3f(gl.getUniformLocation(this.waterProgram, 'u_cameraPos'), eye[0], eye[1], eye[2]);
      gl.bindVertexArray(this.waterVao);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      gl.bindVertexArray(null);
    }
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    const gl = this.gl;
    if (!gl) return;
    if (this.buildingVao) gl.deleteVertexArray(this.buildingVao);
    if (this.waterVao) gl.deleteVertexArray(this.waterVao);
    if (this.buildingProgram) gl.deleteProgram(this.buildingProgram);
    if (this.waterProgram) gl.deleteProgram(this.waterProgram);
  }
}
