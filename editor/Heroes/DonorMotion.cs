using System;
using System.IO;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace Planeptune.Characters;

internal sealed class DonorMotion {
    readonly Quaternion[] frames;
    readonly string[] names;
    readonly float step;
    readonly int count;
    readonly Vector3[]? travel;
    internal bool Travels=>travel!=null;
    internal float Duration=>(count-1)*step;
    internal Vector3 LocalTravel(float seconds){
        if(travel==null)return Vector3.zero;
        float t=Mathf.Clamp(seconds/step,0,count-1);
        int a=(int)t;
        return Vector3.Lerp(travel[a],travel[Math.Min(a+1,count-1)],t-a);
    }
    internal Vector3 Offset{get;private set;}
    readonly byte[][] expressions=new byte[10][];
    readonly Texture2D?[] faces=new Texture2D?[10];
    internal int Expression(bool blink,int mouth){
        if(expressions[9]!=null && (mouth==1 || mouth==3))return (blink?8:6)+(mouth-1)/2;
        return (blink?3:0)+Mathf.Clamp((mouth+1)/2,0,2);
    }
    internal bool AnimatedFace=>expressions[1]!=null;
    internal Texture2D? Face(int index){
        if(expressions[index]==null)return null;
        if(faces[index]==null){
            var t=new Texture2D(2,2);
            if(!ImageConversion.LoadImage(t,expressions[index],true)){
                UnityEngine.Object.Destroy(t);
                throw new InvalidDataException("Face pose");
            }
            faces[index]=t;
        }
        return faces[index];
    }
    internal void Clear(){
        for(int i=0;i<faces.Length;i++){
            if(faces[i]!=null)UnityEngine.Object.Destroy(faces[i]);
            faces[i]=null;
        }
    }

    internal DonorMotion(string path,string expected){
        if(new FileInfo(path).Length>4194304)throw new InvalidDataException("Animation size");
        var data=File.ReadAllBytes(path);
        using var sha=SHA256.Create();
        if(!string.Equals(Convert.ToHexString(sha.ComputeHash(data)),expected,StringComparison.OrdinalIgnoreCase))
            throw new InvalidDataException("Animation SHA-256");
        using var r=new BinaryReader(new MemoryStream(data));
        uint version=r.ReadUInt32();
        if(version!=0x314d5653 && version!=0x324d5653 && version!=0x334d5653 && version!=0x344d5653)throw new InvalidDataException("Animation version");
        int joints=r.ReadUInt16();
        count=r.ReadUInt16();
        step=r.ReadSingle();
        if(joints<16 || joints>128 || count<2 || count>3600 || !(step>=.008f && step<=1f) ||
           count*step>61 || data.Length<12+64*joints+8*joints*count)throw new InvalidDataException("Animation layout");
        names=new string[joints];
        var seen=new HashSet<string>();
        for(int i=0;i<joints;i++){
            string name=Encoding.ASCII.GetString(r.ReadBytes(64)).TrimEnd('\0');
            if(!name.StartsWith("Character1_",StringComparison.Ordinal) || !seen.Add(name))throw new InvalidDataException("Joint");
            names[i]=name;
        }
        frames=new Quaternion[joints*count];
        for(int i=0;i<frames.Length;i++){
            float x=r.ReadInt16()/32767f,y=r.ReadInt16()/32767f,z=r.ReadInt16()/32767f,w=r.ReadInt16()/32767f;
            if(Math.Abs(x*x+y*y+z*z+w*w-1)>.001f)throw new InvalidDataException("Rotation");
            frames[i]=new Quaternion(x,y,z,w);
        }
        int tail=data.Length-12-64*joints-8*joints*count;
        int entries=version==0x334d5653?6:version==0x324d5653?1:0;
        if(version==0x344d5653){
            travel=new Vector3[count];
            for(int i=0;i<count;i++){
                var p=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                if(!(Math.Abs(p.x)<=100 && Math.Abs(p.y)<=100 && Math.Abs(p.z)<=100) || (i==0 && p.sqrMagnitude>0))
                    throw new InvalidDataException("Root motion");
                travel[i]=p;
            }
            entries=r.ReadByte();
            if(entries!=0 && entries!=1 && entries!=6 && entries!=10)throw new InvalidDataException("Face count");
        }
        for(int i=0;i<entries;i++){
            int length=entries==6 || version==0x344d5653?r.ReadInt32():tail;
            if(length<32 || length>r.BaseStream.Length-r.BaseStream.Position)throw new InvalidDataException("Face pose");
            byte[] png=r.ReadBytes(length);
            if(BitConverter.ToUInt32(png,0)!=0x474e5089 || png[16]!=0 || png[17]!=0 ||
               png[20]!=0 || png[21]!=0 || png[18]*256+png[19]>2048 || png[22]*256+png[23]>2048)
                throw new InvalidDataException("Face image");
            expressions[i]=png;
        }
        if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Animation length");
    }

    internal Transform[] Bind(Dictionary<string,Transform> nodes){
        var bones=new Transform[names.Length];
        for(int i=0;i<names.Length;i++)bones[i]=nodes[names[i]];
        return bones;
    }

    internal bool AtPhase(Transform[] bones,Quaternion root,float phase)=>
        Sample(bones,root,Mathf.Clamp01(phase)*(count-1)*step);

    internal bool Sample(Transform[] bones,Quaternion root,float seconds){
        Offset=Vector3.zero;
        float t=seconds/step;
        if(t<0 || t>=count)return false;
        int a=(int)t,b=Math.Min(a+1,count-1);
        if(travel!=null)Offset=root*Vector3.Lerp(travel[a],travel[b],t-a);
        for(int i=0;i<bones.Length;i++){
            var q=Quaternion.Slerp(frames[a*bones.Length+i],frames[b*bones.Length+i],t-a);
            bones[i].rotation=root*q;
        }
        return true;
    }
}
