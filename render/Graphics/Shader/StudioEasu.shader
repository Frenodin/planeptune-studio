Shader "Hidden/Planeptune/FSR1"
{
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        Pass
        {
            ZTest Always ZWrite Off Cull Off
            HLSLPROGRAM
            #pragma only_renderers d3d11
            #pragma target 5.0
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile_fragment _ _LINEAR_TO_SRGB_CONVERSION
            #include "UnityCG.cginc"
            #define A_GPU 1
            #define A_HLSL 1
            #define FSR_EASU_F 1
            #define FSR_RCAS_F 1
            #include "ffx_a.hlsl"
            Texture2D<float4> _SourceTex;
            SamplerState sampler_linear_clamp;
            float4 _StudioOutput;
            float4 DisplayValues(float4 c)
            {
                #if defined(UNITY_COLORSPACE_GAMMA)
                    return saturate(c);
                #else
                    return sqrt(saturate(c));
                #endif
            }
            AF4 FsrEasuRF(AF2 p){return DisplayValues(_SourceTex.GatherRed(sampler_linear_clamp,p));}
            AF4 FsrEasuGF(AF2 p){return DisplayValues(_SourceTex.GatherGreen(sampler_linear_clamp,p));}
            AF4 FsrEasuBF(AF2 p){return DisplayValues(_SourceTex.GatherBlue(sampler_linear_clamp,p));}
            #include "ffx_fsr1.hlsl"
            // URP's final blit has one target. Reconstruct the five samples on
            // the output grid, keeping EASU and RCAS in the same display space.
            static uint4 easuA, easuB, easuC, easuD;
            AF4 FsrRcasLoadF(ASU2 p) {
                float3 rgb;
                uint2 pixel = (uint2)clamp(p, int2(0,0), (int2)_StudioOutput.xy-1);
                FsrEasuF(rgb,pixel,easuA,easuB,easuC,easuD);
                return float4(rgb,1);
            }
            void FsrRcasInputF(inout AF1 r,inout AF1 g,inout AF1 b) {}
            struct V {float4 pos:SV_POSITION; float2 uv:TEXCOORD0;};
            V Vert(float4 position:POSITION,float2 uv:TEXCOORD0){
                V output;output.pos=UnityObjectToClipPos(position);output.uv=uv;return output;
            }
            float4 Frag(V input):SV_Target {
                uint w,h;
                _SourceTex.GetDimensions(w,h);
                float2 size=_StudioOutput.xy;
                float2 uv=input.uv;
                float3 color;
                if(w<size.x && h<size.y){
                    FsrEasuCon(easuA,easuB,easuC,easuD,w,h,w,h,size.x,size.y);
                    uint2 pixel=uint2(uv*size);
                    [branch] if (_StudioOutput.w > 0) {
                        uint4 rcas;
                        FsrRcasCon(rcas, -log2(_StudioOutput.w));
                        FsrRcasF(color.r,color.g,color.b,pixel,rcas);
                        color=saturate(color);
                        if(_StudioOutput.z>0 && input.pos.x>=12 && input.pos.x<24 && input.pos.y<12)
                            return float4(0,1,1,1);
                    } else FsrEasuF(color,pixel,easuA,easuB,easuC,easuD);
                    #if !defined(UNITY_COLORSPACE_GAMMA)
                        color*=color;
                    #endif
                    // Diagnostic only. Enabled exclusively by the isolated graphics test.
                    if(_StudioOutput.z>0 && input.pos.x<12 && input.pos.y<12)
                        return float4(1,0,1,1);
                } else color=_SourceTex.SampleLevel(sampler_linear_clamp,uv,0).rgb;
                #if defined(_LINEAR_TO_SRGB_CONVERSION)
                    color=LinearToGammaSpace(color);
                #endif
                return float4(color,1);
            }
            ENDHLSL
        }
    }
}
