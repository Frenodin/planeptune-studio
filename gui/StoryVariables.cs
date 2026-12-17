using System;
using System.Collections.Generic;
using System.Linq;
using System.Globalization;

namespace Svs.ModManager {
    public sealed class StoryVariables {
        public readonly Dictionary<int,int> numbers=new Dictionary<int,int>(),partners=new Dictionary<int,int>();
        public readonly Dictionary<string,int> flags=new Dictionary<string,int>();
        public readonly Dictionary<int,bool> dungeons=new Dictionary<int,bool>(),muted=new Dictionary<int,bool>();
        public readonly HashSet<int> party=new HashSet<int>(),music=new HashSet<int>();
        public int mapType,zone,screen;
        public bool Silent(int id){
            bool value;
            return muted.TryGetValue(id,out value)?value:muted.TryGetValue(-1,out value) && value;
        }
        public string Apply(string[] r){
            if(r.Length<2)return null;
            int k;
            if(!Int32.TryParse(r[1],NumberStyles.Integer,CultureInfo.InvariantCulture,out k))return null;
            Func<int,int> arg=i=>Int32.Parse(r[i],CultureInfo.InvariantCulture);
            switch(r[0]){
                case "DATABASE_GLOBAL_INT_SET":numbers[k]=arg(2);break;
                case "DATABASE_ADD_GLOBAL_INT":int n;numbers.TryGetValue(k,out n);numbers[k]=checked(n+arg(2));break;
                case "DATABASE_SYSTEM_FLAG_SET":flags[k+"/"+arg(2)]=arg(3);break;
                case "DATABASE_PARTY_IN":party.Add(k);break;
                case "DATABASE_PARTY_OUT":party.Remove(k);
                    foreach(var id in partners.Keys.Where(id=>id==k || partners[id]==k).ToArray())partners.Remove(id);break;
                case "DATABASE_SET_PARTY_PARTNER":partners[k]=arg(2);break;
                case "DATABASE_DUNGEON_OPEN":case "DATABASE_DUNGEON_CLOSE":dungeons[k]=r[0]=="DATABASE_DUNGEON_OPEN";break;
                case "DATABASE_SET_CHARA_VOICE_OFF":
                    bool off=arg(2)!=0;if(k==-1)muted.Clear();muted[k]=off;break;
                case "DATABASE_UNLOCK_GALLERY_BGM":music.Add(k);break;
                case "DATABASE_SET_WORLD_MAP_TYPE":mapType=k;break;
                case "ePARAM_SCENE_TIME_ZONE":zone=k;break;
                case "ePARAM_SCREEN_MODE":screen=k;break;
                default:return null;
            }
            return String.Join(" ",r).TrimEnd();
        }
    }
}
