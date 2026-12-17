Shader "Planeptune/Rebirth" {
    Properties { _MainTex ("Colour", 2D) = "white" {} }
    SubShader {
        Tags { "Queue"="AlphaTest" "RenderType"="TransparentCutout" }
        Pass {
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            struct V {float4 p:SV_POSITION;float2 uv:TEXCOORD0;float light:TEXCOORD1;};
            V vert(appdata_base input) {
                V r;
                r.p=UnityObjectToClipPos(input.vertex);
                r.uv=input.texcoord.xy;
                float key=dot(UnityObjectToWorldNormal(input.normal),normalize(float3(-.25,.78,.57)));
                r.light=.81+.19*smoothstep(-.2,.35,key);
                return r;
            }
            fixed4 frag(V i):SV_Target {
                fixed4 c=tex2D(_MainTex,i.uv);
                clip(c.a-.2);
                return fixed4(c.rgb*i.light,1);
            }
            ENDCG
        }
    }
}
