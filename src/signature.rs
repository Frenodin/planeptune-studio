//! SVSMOD1 is an ASCII ZIP32 comment. Only the comment and its length are
//! excluded from the signed archive. Old archives have a zero-length comment.
use serde_json::{Value,json};
use sha2::{Sha256, Digest};
use std::io::{Read,Seek,SeekFrom};

pub fn comment(file: &mut (impl Read+Seek)) -> Result<Vec<u8>,String> {
    let len=file.seek(SeekFrom::End(0)).map_err(|e|e.to_string())?;
    let mut tail=vec![0;len.min(65557) as usize];
    file.seek(SeekFrom::End(-(tail.len() as i64))).map_err(|e|e.to_string())?;
    file.read_exact(&mut tail).map_err(|e|e.to_string())?;
    let pos=tail.windows(22).enumerate().rev().find(|(i,w)| w.starts_with(b"PK\x05\x06") &&
        i+22+u16::from_le_bytes([w[20],w[21]]) as usize==tail.len()).ok_or("Missing ZIP32 end record")?.0;
    Ok(tail.split_off(pos+22))
}

pub fn verify(file:&mut (impl Read+Seek), tag:&[u8])->Result<Value,String>{
    if !tag.starts_with(b"SVSMOD") && !tag.get(6..8).is_some_and(|p|p==b"1:") {return Ok(Value::Null)}
    let malformed="Invalid SVSMOD1 signature";
    let parts=std::str::from_utf8(tag).map_err(|_|malformed)?.split(':').collect::<Vec<_>>();
    let ["SVSMOD1",pin,hex]=parts.as_slice() else{return Err(malformed.into())};
    if pin.len()!=64 || hex.len()<64 || hex.len()%2!=0 ||
        !pin.bytes().chain(hex.bytes()).all(|b|b.is_ascii_digit()||(b'A'..=b'F').contains(&b)){
        return Err(malformed.into())
    }
    let cms:Vec<u8>=hex.as_bytes().chunks_exact(2).map(|p|u8::from_str_radix(std::str::from_utf8(p).unwrap(),16).unwrap()).collect();
    let len=file.seek(SeekFrom::End(0)).map_err(|e|e.to_string())?.checked_sub(tag.len() as u64+2).ok_or(malformed)?;
    file.rewind().map_err(|e|e.to_string())?;
    let mut reader=file.take(len);
    let mut hash=Sha256::new();
    let mut block=[0;65536];
    while reader.limit()>0 {
        let n=reader.read(&mut block).map_err(|e|e.to_string())?;
        if n==0{return Err("Truncated signed archive".into())}
        hash.update(&block[..n]);
    }
    hash.update([0,0]);
    let data=format!("Planeptune.SvsMod.1\n{pin}\n{:X}",hash.finalize());
    let (author,current)=platform::validate(data.as_bytes(),&cms,pin)?;
    let trusted=current && std::env::current_exe().ok().and_then(|exe|
        std::fs::read_to_string(exe.with_file_name("trusted-mod-signers.sha256")).ok()
    ).is_some_and(|s|s.lines().any(|key|key.trim().eq_ignore_ascii_case(pin)));
    Ok(json!({"author":author,"fingerprint":pin,"trusted":trusted,"current":current}))
}

#[cfg(not(windows))]
mod platform {
    pub fn validate(_: &[u8],_: &[u8],_: &str)->Result<(String,bool),String>{
        Err("Windows CMS verification required for signed packages".into())
    }
}

#[cfg(windows)]
mod platform {
    use super::*;
    use std::ffi::c_void;
    #[repr(C)] struct VerifyParams { size:u32,encoding:u32,provider:usize,callback:usize,arg:usize }
    #[repr(C)] struct Context { encoding:u32,der:*const u8,len:u32,info:*const c_void,store:usize }
    #[link(name="crypt32")]
    unsafe extern "system" {
        fn CryptVerifyDetachedMessageSignature(p:*const VerifyParams,index:u32,sig:*const u8,len:u32,count:u32,parts:*const *const u8,sizes:*const u32,cert:*mut *const Context)->i32;
        fn CertGetNameStringW(cert:*const Context,kind:u32,flags:u32,param:*const u8,name:*mut u16,count:u32)->u32;
        fn CertVerifyTimeValidity(time:*const c_void,info:*const c_void)->i32;
        fn CertFreeCertificateContext(cert:*const Context)->i32;
    }
    struct Cert(*const Context);
    impl Drop for Cert {fn drop(&mut self){unsafe{CertFreeCertificateContext(self.0);}}}
    pub fn validate(data:&[u8],cms:&[u8],pin:&str)->Result<(String,bool),String>{
        let params=VerifyParams{size:std::mem::size_of::<VerifyParams>() as u32,encoding:0x10001,provider:0,callback:0,arg:0};
        let mut ptr=std::ptr::null();
        // CMS and content are bounded by the ZIP comment size. Crypt32 owns the
        // returned certificate and keeps DER and CERT_INFO alive until Drop.
        unsafe{
            if CryptVerifyDetachedMessageSignature(&params,0,cms.as_ptr(),cms.len() as u32,1,&data.as_ptr(),&(data.len() as u32),&mut ptr)==0 || ptr.is_null(){
                return Err("Invalid SVSMOD1 CMS signature".into())
            }
            let cert=Cert(ptr);
            let ctx=&*cert.0;
            let der=std::slice::from_raw_parts(ctx.der,ctx.len as usize);
            if format!("{:X}",Sha256::digest(der))!=pin{return Err("Wrong SVSMOD1 certificate".into())}
            let mut buf=[0u16;257];
            let n=CertGetNameStringW(ptr,3,0,b"2.5.4.3\0".as_ptr(),buf.as_mut_ptr(),buf.len() as u32);
            let name=String::from_utf16_lossy(&buf[..(n as usize).saturating_sub(1).min(buf.len())]);
            let clean=name.chars().filter(|c|!c.is_control() && !matches!(c,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')).take(96).collect();
            Ok((clean,CertVerifyTimeValidity(std::ptr::null(),ctx.info)==0))
        }
    }
}
