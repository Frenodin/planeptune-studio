// Hardware scene renderer. WPF owns the camera, picking, gizmos and labels.
// D3D9Ex only shares the DX11 target with D3DImage, without CPU readback.
#define NOMINMAX
#include <windows.h>
#include <d3d9.h>
#include <d3d11.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <memory>
#include <algorithm>
#include <cmath>
using Microsoft::WRL::ComPtr;
#define API extern "C" __declspec(dllexport)
#define CHECK(x) do { HRESULT hr_=(x); if(FAILED(hr_)) return hr_; } while(0)
struct Vertex { float pos[3], uv[2], normal[3]; };
struct PackedVertex { float pos[3], uv[2]; signed char normal[4]; };
static_assert(sizeof(PackedVertex)==24);
struct Instance { float x[4],y[4],z[4],color[4]; };
struct Mesh { ComPtr<ID3D11Buffer> vb,ib; UINT count; DXGI_FORMAT format; };
struct Texture { ComPtr<ID3D11ShaderResourceView> srv; };
struct Batch { Mesh* mesh; Texture* tex; int first,count,alpha; };
static const char shader[]=R"(
cbuffer Camera : register(b0) { float4 right, up, forward, zplane, ambient, sunlight, direction, mist, sx, sy, sz, effects; }
struct Input {
 float3 p:POSITION; float2 uv:TEXCOORD; float3 n:NORMAL;
 float4 x:WORLD0; float4 y:WORLD1; float4 z:WORLD2; float4 color:COLOR;
};
struct Output { float4 p:SV_Position; float2 uv:TEXCOORD; float3 n:NORMAL; float4 c:COLOR; float distanceZ:TEXCOORD1; float3 sun:TEXCOORD2; float clipY:TEXCOORD3; };
Output vs(Input i) {
 Output o;
 float4 v=float4(i.p,1);
 float4 p=float4(dot(i.x,v),dot(i.y,v),dot(i.z,v),1);
 o.sun=float3(dot(sx,p),dot(sy,p),dot(sz,p)+.5);
 o.clipY=p.y-effects.z;
 if(effects.x==2)p.y=2*effects.z-p.y;
 float depth=dot(forward,p);
 o.p=float4(dot(right,p),dot(up,p),depth*zplane.x+zplane.y,depth);
 if(effects.x==1)o.p=float4(o.sun,1);
 float3x3 w=float3x3(i.x.xyz,i.y.xyz,i.z.xyz);
 float3x3 cof=float3x3(cross(w[1],w[2]),cross(w[2],w[0]),cross(w[0],w[1]));
 o.n=mul(cof,i.n);
 o.uv=i.uv; o.c=i.color; o.distanceZ=depth;
 return o;
}
Texture2D image:register(t0);
Texture2D<float> depthSun:register(t1);
Texture2D reflected:register(t2);
float shade(float3 p,float cosine){
 if(effects.w<=0 || abs(p.x)>.995 || abs(p.y)>.995 || p.z<=0 || p.z>=1)return 1;
 int2 loc=int2((p.xy*float2(.5,-.5)+.5)*2048);
 float blocked=0;
 float bias=.00012+.00036*(1-cosine);
 [unroll]for(int y=-1;y<=1;y++)[unroll]for(int x=-1;x<=1;x++){
    blocked+=depthSun.Load(int3(loc+int2(x,y),0))<p.z-bias ? 1 : 0;
 }
 return 1-effects.w*blocked/9;
}
SamplerState wrapUV:register(s0);
float4 ps(Output i, bool front:SV_IsFrontFace):SV_Target {
 bool water=i.c.a>1;
 float4 c=image.Sample(wrapUV,i.uv)*float4(i.c.rgb,water?i.c.a-2:i.c.a);
 if(effects.x==1){clip(abs(c.a)-.45);return 0;}
 if(effects.x==2)clip(i.clipY-.001);
 clip(abs(c.a)-0.02);
 float3 n=i.n*rsqrt(max(1e-20,dot(i.n,i.n)));
 float diffuse=saturate(dot(n,normalize(direction.xyz))*(front?-1:1));
 float3 lit=saturate(ambient.rgb+diffuse*sunlight.rgb*sunlight.a*shade(i.sun,diffuse));
 float3 result=i.c.a<0 ? c.rgb : lerp(mist.rgb,c.rgb*lit,exp(-mist.a*max(i.distanceZ,0)));
 if(water && effects.y>0 && effects.x==0){
   float4 mirror=reflected.Load(int3(int2(i.p.xy),0));
   result=lerp(result,mirror.rgb,.72*mirror.a);
   c.a=lerp(c.a,.87,mirror.a);
 }
 return float4(result,abs(c.a));
}
)";
struct Device {
    ComPtr<IDirect3D9Ex> d9;
    ComPtr<IDirect3DDevice9Ex> bridge;
    ComPtr<IDirect3DTexture9> target;
    ComPtr<IDirect3DSurface9> surface;
    ComPtr<ID3D11Device> d;
    ComPtr<ID3D11DeviceContext> ctx;
    ComPtr<ID3D11RenderTargetView> color;
    ComPtr<ID3D11DepthStencilView> depth,sunDepth;
    ComPtr<ID3D11RenderTargetView> mirrorColor;
    ComPtr<ID3D11ShaderResourceView> sunView,mirrorView;
    int passes=0;
    HRESULT ensureEffects(bool shadow,bool mirror){
        D3D11_TEXTURE2D_DESC t{};
        t.MipLevels=t.ArraySize=t.SampleDesc.Count=1;
        // The previous frame unbinds both SRVs and restores the main depth target.
        if(!shadow){sunView.Reset();sunDepth.Reset();}
        if(!mirror){mirrorView.Reset();mirrorColor.Reset();}
        if(shadow && !sunView){
            ComPtr<ID3D11Texture2D> surface;
            t.Width=t.Height=2048;t.Format=DXGI_FORMAT_R16_TYPELESS;
            t.BindFlags=D3D11_BIND_DEPTH_STENCIL|D3D11_BIND_SHADER_RESOURCE;
            CHECK(d->CreateTexture2D(&t,nullptr,&surface));
            D3D11_DEPTH_STENCIL_VIEW_DESC z{};
            z.Format=DXGI_FORMAT_D16_UNORM;z.ViewDimension=D3D11_DSV_DIMENSION_TEXTURE2D;
            CHECK(d->CreateDepthStencilView(surface.Get(),&z,&sunDepth));
            D3D11_SHADER_RESOURCE_VIEW_DESC s{};
            s.Format=DXGI_FORMAT_R16_UNORM;s.ViewDimension=D3D11_SRV_DIMENSION_TEXTURE2D;s.Texture2D.MipLevels=1;
            CHECK(d->CreateShaderResourceView(surface.Get(),&s,&sunView));
        }
        if(mirror && !mirrorView){
            ComPtr<ID3D11Texture2D> surface;
            t.Width=UINT(viewport.Width);t.Height=UINT(viewport.Height);
            t.Format=DXGI_FORMAT_R8G8B8A8_UNORM;t.BindFlags=D3D11_BIND_RENDER_TARGET|D3D11_BIND_SHADER_RESOURCE;
            CHECK(d->CreateTexture2D(&t,nullptr,&surface));
            CHECK(d->CreateRenderTargetView(surface.Get(),nullptr,&mirrorColor));
            CHECK(d->CreateShaderResourceView(surface.Get(),nullptr,&mirrorView));
        }
        return S_OK;
    }
    ComPtr<ID3D11DepthStencilState> transparent;
    ComPtr<ID3D11RasterizerState> raster;
    ComPtr<ID3D11SamplerState> sample;
    ComPtr<ID3D11BlendState> blend;
    ComPtr<ID3D11VertexShader> vs;
    ComPtr<ID3D11PixelShader> ps;
    ComPtr<ID3D11InputLayout> layout;
    ComPtr<ID3D11Query> ready;
    ComPtr<IDXGIDevice2> signalDevice;
    HANDLE completed=nullptr;
    ~Device(){if(completed)CloseHandle(completed);}
    ComPtr<ID3D11Buffer> camera,instances;
    UINT capacity=0;
    D3D11_VIEWPORT viewport{};
    HRESULT buffer(UINT type, UINT bytes,const void* src,ID3D11Buffer** out) {
        D3D11_BUFFER_DESC b{};
        b.Usage=src?D3D11_USAGE_IMMUTABLE:D3D11_USAGE_DYNAMIC;
        b.BindFlags=type;b.ByteWidth=bytes;b.CPUAccessFlags=src?0:D3D11_CPU_ACCESS_WRITE;
        D3D11_SUBRESOURCE_DATA data{src,0,0};
        return d->CreateBuffer(&b,src?&data:nullptr,out);
    }
    HRESULT init(HWND hwnd) {
        CHECK(Direct3DCreate9Ex(D3D_SDK_VERSION,&d9));
        D3DPRESENT_PARAMETERS pp{};
        pp.Windowed=TRUE;pp.SwapEffect=D3DSWAPEFFECT_DISCARD;pp.hDeviceWindow=hwnd;
        pp.BackBufferWidth=pp.BackBufferHeight=1;
        CHECK(d9->CreateDeviceEx(0,D3DDEVTYPE_HAL,hwnd,D3DCREATE_HARDWARE_VERTEXPROCESSING|
            D3DCREATE_MULTITHREADED|D3DCREATE_FPU_PRESERVE,&pp,nullptr,&bridge));
        D3D_FEATURE_LEVEL level=D3D_FEATURE_LEVEL_11_0;
        CHECK(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            &level,1,D3D11_SDK_VERSION,&d,nullptr,&ctx));
        ComPtr<ID3DBlob> v,p;
        CHECK(D3DCompile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,"vs","vs_5_0",0,0,&v,nullptr));
        CHECK(D3DCompile(shader,sizeof(shader)-1,nullptr,nullptr,nullptr,"ps","ps_5_0",0,0,&p,nullptr));
        CHECK(d->CreateVertexShader(v->GetBufferPointer(),v->GetBufferSize(),nullptr,&vs));
        CHECK(d->CreatePixelShader(p->GetBufferPointer(),p->GetBufferSize(),nullptr,&ps));
        const auto f=DXGI_FORMAT_R32G32B32A32_FLOAT;
        const auto inst=D3D11_INPUT_PER_INSTANCE_DATA;
        D3D11_INPUT_ELEMENT_DESC desc[]={
            {"POSITION",0,DXGI_FORMAT_R32G32B32_FLOAT,0,0,D3D11_INPUT_PER_VERTEX_DATA,0},
            {"TEXCOORD",0,DXGI_FORMAT_R32G32_FLOAT,0,12,D3D11_INPUT_PER_VERTEX_DATA,0},
            {"NORMAL",0,DXGI_FORMAT_R8G8B8A8_SNORM,0,20,D3D11_INPUT_PER_VERTEX_DATA,0},
            {"WORLD",0,f,1,0,inst,1},{"WORLD",1,f,1,16,inst,1},{"WORLD",2,f,1,32,inst,1},{"COLOR",0,f,1,48,inst,1}};
        CHECK(d->CreateInputLayout(desc,7,v->GetBufferPointer(),v->GetBufferSize(),&layout));
        D3D11_RASTERIZER_DESC rs{};
        rs.FillMode=D3D11_FILL_SOLID;rs.CullMode=D3D11_CULL_NONE;rs.DepthClipEnable=TRUE;
        CHECK(d->CreateRasterizerState(&rs,&raster));
        D3D11_SAMPLER_DESC ss{};
        ss.Filter=D3D11_FILTER_MIN_MAG_LINEAR_MIP_POINT;
        ss.AddressU=ss.AddressV=ss.AddressW=D3D11_TEXTURE_ADDRESS_WRAP;
        ss.ComparisonFunc=D3D11_COMPARISON_NEVER;
        CHECK(d->CreateSamplerState(&ss,&sample));
        D3D11_BLEND_DESC bs{};
        bs.RenderTarget[0]={TRUE,D3D11_BLEND_SRC_ALPHA,D3D11_BLEND_INV_SRC_ALPHA,D3D11_BLEND_OP_ADD,
            D3D11_BLEND_ONE,D3D11_BLEND_INV_SRC_ALPHA,D3D11_BLEND_OP_ADD,D3D11_COLOR_WRITE_ENABLE_ALL};
        CHECK(d->CreateBlendState(&bs,&blend));
        D3D11_DEPTH_STENCIL_DESC ds{};
        ds.DepthEnable=TRUE;ds.DepthFunc=D3D11_COMPARISON_LESS_EQUAL;
        CHECK(d->CreateDepthStencilState(&ds,&transparent));
        D3D11_QUERY_DESC query{D3D11_QUERY_EVENT,0};
        CHECK(d->CreateQuery(&query,&ready));
        if(SUCCEEDED(d.As(&signalDevice)))completed=CreateEventW(nullptr,FALSE,FALSE,nullptr);
        return buffer(D3D11_BIND_CONSTANT_BUFFER,192,nullptr,&camera);
    }
    HRESULT resize(UINT w,UINT h) {
        ctx->OMSetRenderTargets(0,nullptr,nullptr);
        mirrorView.Reset();mirrorColor.Reset();
        color.Reset();depth.Reset();surface.Reset();target.Reset();
        HANDLE shared=nullptr;
        CHECK(bridge->CreateTexture(w,h,1,D3DUSAGE_RENDERTARGET,D3DFMT_A8R8G8B8,D3DPOOL_DEFAULT,&target,&shared));
        CHECK(target->GetSurfaceLevel(0,&surface));
        ComPtr<ID3D11Texture2D> t;
        CHECK(d->OpenSharedResource(shared,IID_PPV_ARGS(&t)));
        CHECK(d->CreateRenderTargetView(t.Get(),nullptr,&color));
        D3D11_TEXTURE2D_DESC z{};
        z.Width=w;z.Height=h;z.MipLevels=z.ArraySize=z.SampleDesc.Count=1;
        z.Format=DXGI_FORMAT_D24_UNORM_S8_UINT;z.BindFlags=D3D11_BIND_DEPTH_STENCIL;
        CHECK(d->CreateTexture2D(&z,nullptr,&t));
        CHECK(d->CreateDepthStencilView(t.Get(),nullptr,&depth));
        viewport={0,0,float(w),float(h),0,1};
        return S_OK;
    }
    HRESULT upload(ID3D11Buffer* b,const void* src,size_t size){
        D3D11_MAPPED_SUBRESOURCE map;
        CHECK(ctx->Map(b,0,D3D11_MAP_WRITE_DISCARD,0,&map));
        memcpy(map.pData,src,size);ctx->Unmap(b,0);
        return S_OK;
    }
    HRESULT draw(float* view,Instance* data,int n,Batch* groups,int count) {
        if(n<0 || n>1000000)return E_INVALIDARG;
        if(!instances || UINT(n)>capacity) {
            capacity=UINT(n)+256;
            CHECK(buffer(D3D11_BIND_VERTEX_BUFFER,capacity*sizeof(Instance),nullptr,&instances));
        }
        passes=0;
        CHECK(ensureEffects(view[47]>0,view[45]>0));
        if(n)CHECK(upload(instances.Get(),data,n*sizeof(Instance)));
        const float clear[4]={};
        ctx->ClearRenderTargetView(color.Get(),clear);
        ctx->ClearDepthStencilView(depth.Get(),D3D11_CLEAR_DEPTH,1,0);
        ctx->OMSetRenderTargets(1,color.GetAddressOf(),depth.Get());
        ctx->OMSetBlendState(blend.Get(),nullptr,~0u);
        ctx->RSSetState(raster.Get());ctx->RSSetViewports(1,&viewport);
        ctx->IASetInputLayout(layout.Get());
        ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ctx->VSSetShader(vs.Get(),nullptr,0);ctx->PSSetShader(ps.Get(),nullptr,0);
        ctx->VSSetConstantBuffers(0,1,camera.GetAddressOf());ctx->PSSetConstantBuffers(0,1,camera.GetAddressOf());ctx->PSSetSamplers(0,1,sample.GetAddressOf());
        UINT stride[]={sizeof(PackedVertex),sizeof(Instance)},offset[]={0,0};
        ctx->OMSetDepthStencilState(nullptr,0);
        auto render=[&](bool opaque){
        int alpha=0;
        ctx->OMSetDepthStencilState(nullptr,0);
        for(int i=0;i<count;i++){
            auto &b=groups[i];
            if(opaque && b.alpha)break;
            if(b.alpha!=alpha) {
                alpha=b.alpha;
                ctx->OMSetDepthStencilState(alpha?transparent.Get():nullptr,0);
            }
            ID3D11Buffer* bufs[]={b.mesh->vb.Get(),instances.Get()};
            ctx->IASetVertexBuffers(0,2,bufs,stride,offset);
            ctx->IASetIndexBuffer(b.mesh->ib.Get(),b.mesh->format,0);
            ctx->PSSetShaderResources(0,1,b.tex->srv.GetAddressOf());
            ctx->DrawIndexedInstanced(b.mesh->count,b.count,0,0,b.first);
        }
        };
        ID3D11ShaderResourceView* none[2]={nullptr,nullptr};
        if(view[47]>0){
            view[44]=1;
            CHECK(upload(camera.Get(),view,192));
            D3D11_VIEWPORT shadowViewport{0,0,2048,2048,0,1};
            ctx->RSSetViewports(1,&shadowViewport);
            ctx->OMSetRenderTargets(0,nullptr,sunDepth.Get());
            ctx->ClearDepthStencilView(sunDepth.Get(),D3D11_CLEAR_DEPTH,1,0);
            render(true);passes|=1;
            ctx->OMSetRenderTargets(0,nullptr,nullptr);
            ctx->RSSetViewports(1,&viewport);
            ctx->PSSetShaderResources(1,1,sunView.GetAddressOf());
        }
        if(view[45]>0){
            view[44]=2;
            CHECK(upload(camera.Get(),view,192));
            ctx->OMSetRenderTargets(1,mirrorColor.GetAddressOf(),depth.Get());
            ctx->ClearRenderTargetView(mirrorColor.Get(),clear);
            render(true);passes|=2;
            ctx->OMSetRenderTargets(0,nullptr,nullptr);
            ctx->ClearDepthStencilView(depth.Get(),D3D11_CLEAR_DEPTH,1,0);
            ctx->PSSetShaderResources(2,1,mirrorView.GetAddressOf());
        }
        view[44]=0;
        CHECK(upload(camera.Get(),view,192));
        ctx->OMSetRenderTargets(1,color.GetAddressOf(),depth.Get());
        render(false);
        ctx->PSSetShaderResources(1,2,none);
        // Flush only submits the command list. WPF reads through another device,
        // so wait for completion before handing the shared surface back to D3D9.
        // Avoid Sleep(1) rounding up to a Windows timer tick while the GPU
        // has already finished. Keep the query path for older DXGI drivers.
        if(completed && signalDevice){
            ctx->Flush();
            if(SUCCEEDED(signalDevice->EnqueueSetEvent(completed))){
                DWORD result=WaitForSingleObject(completed,1500);
                if(result==WAIT_OBJECT_0)return d->GetDeviceRemovedReason();
                signalDevice.Reset();
                return result==WAIT_TIMEOUT?DXGI_ERROR_WAIT_TIMEOUT:HRESULT_FROM_WIN32(GetLastError());
            }
            signalDevice.Reset();
        }
        ctx->End(ready.Get());
        ctx->Flush();
        ULONGLONG start=GetTickCount64();
        HRESULT hr;
        while((hr=ctx->GetData(ready.Get(),nullptr,0,D3D11_ASYNC_GETDATA_DONOTFLUSH))==S_FALSE) {
            if(GetTickCount64()-start>1500)return DXGI_ERROR_WAIT_TIMEOUT;
            if(GetTickCount64()-start>2)Sleep(1);
            else SwitchToThread();
        }
        return hr;
    }
};

API HRESULT startScene(HWND window,Device** out) {
    auto dev=new(std::nothrow) Device;
    if(!dev)return E_OUTOFMEMORY;
    *out=dev;return dev->init(window);
}
API HRESULT sizeScene(Device* dev,int w,int h,IDirect3DSurface9** out) {
    CHECK(dev->resize(w,h));*out=dev->surface.Get();return S_OK;
}
API HRESULT drawSceneLit(Device* dev,float* view,Instance* data,int n,Batch* groups,int count) {
    float legacy[48]={};
    memcpy(legacy,view,128);
    return dev->draw(legacy,data,n,groups,count);
}
API HRESULT drawWorldLit(Device* dev,float* view,Instance* data,int n,Batch* groups,int count) {
    return dev->draw(view,data,n,groups,count);
}
API int worldPasses(Device* dev){
    return dev->passes;
}
// Query the adapter that owns this device. On some WDDM versions the
// performance counter counts each presentation of a shared surface again.
API long long sceneMemory(Device* dev) {
    ComPtr<IDXGIDevice> source;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIAdapter3> budget;
    DXGI_QUERY_VIDEO_MEMORY_INFO info{};
    if(FAILED(dev->d.As(&source)) || FAILED(source->GetAdapter(&adapter)) ||
       FAILED(adapter.As(&budget)) ||
       FAILED(budget->QueryVideoMemoryInfo(0,DXGI_MEMORY_SEGMENT_GROUP_LOCAL,&info)))return -1;
    return static_cast<long long>(info.CurrentUsage);
}
API void clearScene(Device* dev) {
    dev->ctx->ClearState();
    dev->ctx->Flush();
    ComPtr<IDXGIDevice3> dxgi;
    if(SUCCEEDED(dev->d.As(&dxgi)))dxgi->Trim();
}
// Drop resources tied to a specific map and window size before reusing the device.
API HRESULT parkScene(Device* dev) {
    CHECK(dev->d->GetDeviceRemovedReason());
    dev->ctx->ClearState();
    dev->instances.Reset();dev->capacity=0;
    dev->mirrorView.Reset();dev->mirrorColor.Reset();
    dev->sunView.Reset();dev->sunDepth.Reset();
    dev->color.Reset();dev->depth.Reset();
    dev->surface.Reset();dev->target.Reset();
    clearScene(dev);
    return S_OK;
}
API void stopScene(Device* dev) {delete dev;}
API void dropMesh(Mesh* mesh) {delete mesh;}
API void dropTexture(Texture* tex) {delete tex;}
API HRESULT makeMesh(Device* dev,Vertex* v,UINT n,UINT* idx,UINT m,Mesh** out) {
    if(!m || m%3 || !n || n>16000000 || m>64000000)return E_INVALIDARG;
    for(UINT j=0;j<m;j+=3){
        auto a=idx[j],b=idx[j+1],c=idx[j+2];
        if(a>=n || b>=n || c>=n)return E_INVALIDARG;
        float u[3],w[3];
        for(int k=0;k<3;k++){
            u[k]=v[b].pos[k]-v[a].pos[k];
            w[k]=v[c].pos[k]-v[a].pos[k];
        }
        for(int k=0;k<3;k++){
            int y=(k+1)%3,z=(k+2)%3;
            float t=u[y]*w[z]-u[z]*w[y];
            v[a].normal[k]+=t;v[b].normal[k]+=t;v[c].normal[k]+=t;
        }
    }
    for(UINT j=0;j<n;j++){
        float* p=v[j].normal;
        float len=std::sqrt(p[0]*p[0]+p[1]*p[1]+p[2]*p[2]);
        // Compact into private upload scratch. Positions and UVs remain float32.
        PackedVertex packed{};
        memcpy(packed.pos,v[j].pos,sizeof(packed.pos));
        memcpy(packed.uv,v[j].uv,sizeof(packed.uv));
        if(len>0)for(int k=0;k<3;k++)
            packed.normal[k]=static_cast<signed char>(std::round(127*(p[k]/len)));
        memcpy(reinterpret_cast<BYTE*>(v)+j*sizeof(PackedVertex),&packed,sizeof(packed));
    }
    Mesh mesh;
    mesh.count=m;
    CHECK(dev->buffer(D3D11_BIND_VERTEX_BUFFER,n*sizeof(PackedVertex),v,&mesh.vb));
    mesh.format=DXGI_FORMAT_R32_UINT;
    if(n<=65535) {
        mesh.format=DXGI_FORMAT_R16_UINT;
        // The managed caller supplies a private copy of the validated index stream.
        for(UINT i=0;i<m;i++) {
            auto small=static_cast<unsigned short>(idx[i]);
            memcpy(reinterpret_cast<char*>(idx)+2*i,&small,2);
        }
        CHECK(dev->buffer(D3D11_BIND_INDEX_BUFFER,m*2,idx,&mesh.ib));
    } else {
        CHECK(dev->buffer(D3D11_BIND_INDEX_BUFFER,m*sizeof(UINT),idx,&mesh.ib));
    }
    *out=new(std::nothrow) Mesh(mesh);
    return *out?S_OK:E_OUTOFMEMORY;
}
// Compress terrain with an RMS bound of 7/255. For cutouts, BC3
// must preserve every alpha sample exactly, including zero coverage.
static bool packBlocks(const BYTE* src,UINT w,UINT h,BYTE* dst,int* rms100,bool alpha) {
    unsigned long long error=0;
    for(UINT y=0;y<h;y+=4)for(UINT x=0;x<w;x+=4) {
        const BYTE* block[16];
        int lo[]={255,255,255},hi[]={0,0,0};
        for(int i=0;i<16;i++){
            const BYTE* p=src+4*((y+i/4)*w+x+i%4);
            block[i]=p;
            for(int j=0;j<3;j++){lo[j]=std::min(lo[j],int(p[j]));hi[j]=std::max(hi[j],int(p[j]));}
        }
        if(alpha){
            BYTE a=block[0][3],b=a;
            unsigned long long mask=0;
            for(int i=1;i<16;++i){
                BYTE value=block[i][3];
                if(value==a)continue;
                if(b!=a && value!=b)return false;
                b=value;
                mask|=1ull<<(3*i);
            }
            mask=(mask<<16)|(UINT(b)<<8)|a;
            memcpy(dst,&mask,8);dst+=8;
        }
        // Select the diagonal using the dominant channel and its correlations.
        int axis=0;
        for(int j=1;j<3;j++)if(hi[j]-lo[j]>hi[axis]-lo[axis])axis=j;
        int endpoints[2]={};
        for(int j=0;j<3;j++){
            int corr=0;
            for(auto p:block)corr+=(2*p[axis]-lo[axis]-hi[axis])*(2*p[j]-lo[j]-hi[j]);
            int inset=(hi[j]-lo[j])/16;
            int a=hi[j]-inset,b=lo[j]+inset;
            if(corr<0)std::swap(a,b);
            int levels=j==1?63:31,shift=j==2?11:j*5;
            endpoints[0]|=((a*levels+127)/255)<<shift;
            endpoints[1]|=((b*levels+127)/255)<<shift;
        }
        if(endpoints[0]<endpoints[1])std::swap(endpoints[0],endpoints[1]);
        int palette[4][3];
        for(int j=0;j<3;j++){
            for(int k=0;k<2;k++){
                int bits=j==1?6:5;
                int v=(endpoints[k]>>(j==2?11:j*5))&((1<<bits)-1);
                palette[k][j]=(v<<(8-bits))|(v>>(2*bits-8));
            }
            palette[2][j]=(2*palette[0][j]+palette[1][j])/3;
            palette[3][j]=(palette[0][j]+2*palette[1][j])/3;
        }
        UINT codes=0;
        for(int i=0;i<16;i++){
            int best=200000,chosen=0;
            for(int k=0;k<4;k++){
                int score=0;
                for(int j=0;j<3;j++){int delta=block[i][j]-palette[k][j];score+=delta*delta;}
                if(score<best){best=score;chosen=k;}
            }
            error+=best;codes|=UINT(chosen)<<(i*2);
        }
        UINT colors=UINT(endpoints[0])|(UINT(endpoints[1])<<16);
        memcpy(dst,&colors,4);memcpy(dst+4,&codes,4);dst+=8;
        if(error>49ull*w*h*3)return false;
    }
    *rms100=int(std::round(100*std::sqrt(double(error)/(w*h*3))));
    return true;
}
API HRESULT makeTexture(Device* dev,UINT w,UINT h,const void* rgba,Texture** out,int compress,int* rms100) {
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width=w;desc.Height=h;desc.MipLevels=desc.ArraySize=desc.SampleDesc.Count=1;
    desc.Format=DXGI_FORMAT_B8G8R8A8_UNORM;desc.Usage=D3D11_USAGE_IMMUTABLE;
    desc.BindFlags=D3D11_BIND_SHADER_RESOURCE;
    D3D11_SUBRESOURCE_DATA data{rgba,w*4,0};
    std::unique_ptr<BYTE[]> blocks;
    *rms100=-1;
    if(compress && w>=128 && h>=128 && w<=4096 && h<=4096 && !(w%4 || h%4)) {
        auto src=static_cast<const BYTE*>(rgba);
        bool alpha=false;
        for(UINT i=3;i<w*h*4;i+=4)if(src[i]!=255){alpha=true;break;}
        blocks.reset(new(std::nothrow) BYTE[alpha?w*h:w*h/2]);
        if(blocks && packBlocks(src,w,h,blocks.get(),rms100,alpha)){
            desc.Format=alpha?DXGI_FORMAT_BC3_UNORM:DXGI_FORMAT_BC1_UNORM;
            data.pSysMem=blocks.get();data.SysMemPitch=alpha?w*4:w*2;
            if(alpha)*rms100+=1000;
        }
    }
    ComPtr<ID3D11Texture2D> t;
    CHECK(dev->d->CreateTexture2D(&desc,&data,&t));
    Texture tex;
    CHECK(dev->d->CreateShaderResourceView(t.Get(),nullptr,&tex.srv));
    *out=new(std::nothrow) Texture(tex);
    return *out?S_OK:E_OUTOFMEMORY;
}
