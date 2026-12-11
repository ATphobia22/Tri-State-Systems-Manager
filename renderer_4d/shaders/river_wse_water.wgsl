struct FrameUniforms {
    view_proj: mat4x4<f32>,
    camera_pos_ft: vec3<f32>,
    time_sec: f32,
    sun_dir: vec3<f32>,
    wse_stage_offset_ft: f32,
};

@group(0) @binding(0) var<uniform> frame: FrameUniforms;
@group(0) @binding(1) var linear_sampler: sampler;
@group(0) @binding(2) var dtm_navd88_tex: texture_2d<f32>;
@group(0) @binding(3) var wse_navd88_tex: texture_2d<f32>;
@group(0) @binding(4) var velocity_vec_tex: texture_2d<f32>;

struct VertexInput {
    @location(0) pos_ft: vec3<f32>,
    @location(1) uv: vec2<f32>,
};

struct VertexOutput {
    @builtin(position) clip_pos: vec4<f32>,
    @location(0) world_pos_ft: vec3<f32>,
    @location(1) uv: vec2<f32>,
    @location(2) depth_ft: f32,
};

@vertex
fn vs_main(in: VertexInput) -> VertexOutput {
    var out: VertexOutput;
    let ground_navd88 = textureSampleLevel(dtm_navd88_tex, linear_sampler, in.uv, 0.0).r;
    let wse_navd88 = textureSampleLevel(wse_navd88_tex, linear_sampler, in.uv, 0.0).r + frame.wse_stage_offset_ft;
    let depth_ft = wse_navd88 - ground_navd88;

    var displaced_pos = in.pos_ft;
    displaced_pos.z = wse_navd88;

    out.world_pos_ft = displaced_pos;
    out.uv = in.uv;
    out.depth_ft = depth_ft;
    out.clip_pos = frame.view_proj * vec4<f32>(displaced_pos, 1.0);
    return out;
}

@fragment
fn fs_main(in: VertexOutput) -> @location(0) vec4<f32> {
    if (in.depth_ft <= 0.01) {
        discard;
    }

    let vel_fps = textureSample(velocity_vec_tex, linear_sampler, in.uv).rg;
    let flow_uv_1 = in.uv * 24.0 - vel_fps * frame.time_sec * 0.015;
    let flow_uv_2 = in.uv * 48.0 - vel_fps * frame.time_sec * 0.028 + vec2<f32>(0.37, 0.61);

    let wave_x = sin(flow_uv_1.x * 6.2831853) * 0.5 + cos(flow_uv_2.y * 6.2831853) * 0.5;
    let wave_y = cos(flow_uv_1.y * 6.2831853) * 0.5 + sin(flow_uv_2.x * 6.2831853) * 0.5;
    let normal = normalize(vec3<f32>(wave_x * 0.08, wave_y * 0.08, 1.0));

    let view_dir = normalize(frame.camera_pos_ft - in.world_pos_ft);
    let fresnel = pow(1.0 - max(dot(normal, view_dir), 0.0), 5.0) * 0.96 + 0.04;

    let extinction = vec3<f32>(0.42, 0.24, 0.19);
    let transmittance = exp(-extinction * clamp(in.depth_ft, 0.0, 25.0));
    let shallow_bed = vec3<f32>(0.32, 0.27, 0.20);
    let deep_river = vec3<f32>(0.06, 0.14, 0.16);
    let water_body = mix(deep_river, shallow_bed, transmittance);

    let speed_fps = length(vel_fps);
    let shoreline_foam = smoothstep(0.45, 0.02, in.depth_ft) * (0.5 + 0.5 * wave_x);
    let turbulence_foam = smoothstep(4.5, 9.0, speed_fps) * 0.45;
    let foam_factor = clamp(shoreline_foam + turbulence_foam, 0.0, 1.0);

    let half_vec = normalize(normalize(frame.sun_dir) + view_dir);
    let specular = pow(max(dot(normal, half_vec), 0.0), 128.0) * 1.25;
    let sky_reflection = vec3<f32>(0.58, 0.72, 0.86);

    var final_rgb = mix(water_body, sky_reflection, fresnel) + vec3<f32>(specular);
    final_rgb = mix(final_rgb, vec3<f32>(0.93, 0.95, 0.96), foam_factor);

    let alpha = clamp(0.45 + in.depth_ft * 0.25, 0.45, 0.94);
    return vec4<f32>(final_rgb, alpha);
}
