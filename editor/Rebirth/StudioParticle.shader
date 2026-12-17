Shader "Planeptune/StudioParticle" {
 Properties {
  _MainTex ("Texture", 2D) = "white" {}
  _Tint ("Tint", Color) = (1,1,1,1)
  _Dest ("Destination", Float) = 10
 }
 SubShader {
  Tags {"Queue"="Transparent" "RenderType"="Transparent" "IgnoreProjector"="True"}
  Blend SrcAlpha [_Dest]
  Cull Off Lighting Off ZWrite Off
  Pass {
   CGPROGRAM
   #pragma vertex vert
   #pragma fragment frag
   #include "UnityCG.cginc"
   struct Input { float4 vertex : POSITION; float2 uv : TEXCOORD0; fixed4 color : COLOR; };
   struct Output { float4 position : SV_POSITION; float2 uv : TEXCOORD0; fixed4 color : COLOR; };
   sampler2D _MainTex;
   float4 _MainTex_ST;
   fixed4 _Tint;
   Output vert(Input v) {
    Output o;
    o.position = UnityObjectToClipPos(v.vertex);
    o.uv = TRANSFORM_TEX(v.uv, _MainTex);
    o.color = v.color * _Tint;
    return o;
   }
   fixed4 frag(Output i) : SV_Target { return tex2D(_MainTex,i.uv)*i.color; }
   ENDCG
  }
 }
}
