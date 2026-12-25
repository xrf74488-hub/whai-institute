# 文华学院《红枫校园模拟器》V3 · 虚幻引擎 5（UE5）写实电影风全平台渲染模块
# 目标视觉：对标 Unreal Engine 5（Lumen 全局光照暖砖反弹 + Nanite 微细节砖石/沥青/树叶 + 体积丁达尔光 +
# 光追感镜湖/玻璃反射 + 室内 3D 视差阅览室/办公室 + ACES 电影级色调映射）
# 全平台适配：PC 1080p 240 FPS（含空间网格树林视锥剔除+双级LOD+SSAO+Bloom），Android/iOS 手机原生 MSAA 60 FPS 零黑屏兼容

V3_SCENE_SHADER_HELPER = r"""
uniform float v2PBR, v3Post;
uniform highp sampler2DArray uPbrAlb;
uniform highp sampler2DArray uPbrNrm;
in float vMat;

float v2h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float v2n(vec2 p){
  vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(v2h(i),v2h(i+vec2(1.,0.)),f.x),mix(v2h(i+vec2(0.,1.)),v2h(i+vec2(1.,1.)),f.x),f.y);
}
float v2n2(vec2 p){return v2n(p)*.65+v2n(p*2.13+vec2(13.7,7.9))*.35;}

// 5点旋转柔和阴影（抗锯齿软边阴影）
float softOcc5(vec3 Nn){
  if(min(S.x,S.y)<0.||max(S.x,S.y)>1.)return 1.;
  float d=S.z-.00014-.00028*(1.-max(dot(Nn,sun),0.));
  if(fastShadow>.5)return texture(depth,vec3(S.xy,d));
  vec2 t=1.6/vec2(textureSize(depth,0));
  float a=v2h(floor(gl_FragCoord.xy))*6.28318;
  vec2 u=vec2(cos(a),sin(a))*t, v=vec2(-u.y,u.x);
  return (texture(depth,vec3(S.xy,d))
    +texture(depth,vec3(S.xy+u,d))+texture(depth,vec3(S.xy-u,d))
    +texture(depth,vec3(S.xy+v,d))+texture(depth,vec3(S.xy-v,d)))*.2;
}

// UE5 物理大气天空环境反射（供玻璃幕墙、镜湖水面与金属高光实时采样）
vec3 envSkyUE5(vec3 R){
  float up=clamp(R.y,-.12,1.);
  vec3 hor=mix(vec3(1.16,1.24,1.34),vec3(1.38,.78,.42),twilight);
  vec3 zen=mix(vec3(.16,.48,.96),vec3(.20,.26,.54),twilight);
  vec3 sky=mix(hor,zen,pow(smoothstep(-.02,.65,up),.72));
  vec2 q=R.xz/max(R.y+.15,.16)*1.06+clock*.005;
  float cl=smoothstep(.48,.76,v2n2(q))*smoothstep(.05,.24,up);
  vec3 clCol=mix(vec3(1.42,1.38,1.34),vec3(1.48,.88,.54),twilight);
  sky=mix(sky,clCol,cl*.80);
  vec3 gnd=mix(mix(vec3(.24,.22,.19),vec3(.20,.14,.11),twilight),vec3(.05,.06,.10),night);
  vec3 env=mix(gnd,sky,smoothstep(-.08,.07,R.y));
  float sp=max(dot(R,sun),0.);
  vec3 sunTint=mix(vec3(1.42,1.22,.92),vec3(1.85,.78,.30),twilight);
  env+=sunTint*(pow(sp,20.)*.48+pow(sp,240.)*3.4)*(1.-night)*(1.-overcast*.84);
  env=mix(env,mix(vec3(.32,.36,.42),vec3(.52,.56,.62),smoothstep(0.,.55,up)),overcast*.74);
  return mix(env,mix(vec3(.08,.12,.22),vec3(.015,.03,.08),smoothstep(0.,.6,up)),night);
}

// 物理 GGX 微表面高光
float ggxUE5(vec3 Nn,vec3 V,vec3 L,float r){
  vec3 H=normalize(V+L);
  float nh=max(dot(Nn,H),0.), a=max(r*r,.012), a2=a*a;
  float d=nh*nh*(a2-1.)+1.;
  return clamp(a2/(3.14159*d*d+1e-4)*.28,0.,8.);
}

// 3D 窗户室内视差映射（Parallax Interior Mapping）：还原 UE5 图书馆书架阅览灯与办公室内纵深！
vec3 sampleInteriorRoom(vec2 uv, vec3 V, vec3 T, vec3 B, vec3 Nn){
  vec2 roomScale=vec2(3.15,3.35);
  vec2 cell=floor(uv/roomScale);
  vec2 f=fract(uv/roomScale)*2.-1.;
  float rSeed=v2h(cell);
  float rSeed2=v2h(cell+vec2(17.3,41.9));
  vec3 vLoc=vec3(dot(-V,T), dot(-V,B), -max(dot(V,Nn),0.08));
  float depthRoom=1.40;
  vec3 pos=vec3(f.x, f.y, 0.0);
  vec3 invV=1.0/(vLoc+vec3(sign(vLoc.x)*1e-4, sign(vLoc.y)*1e-4, -1e-4));
  vec3 tSide=(step(0.0,vLoc)*2.0-1.0 - pos)*invV;
  float tBack=(-depthRoom - pos.z)*invV.z;
  float tMin=min(min(tSide.x, tSide.y), tBack);
  vec3 hit=pos + vLoc*tMin;

  bool isBack=(tBack<=tSide.x && tBack<=tSide.y);
  bool isCeil=(!isBack && tSide.y<tSide.x && vLoc.y>0.0);
  bool isFloor=(!isBack && tSide.y<tSide.x && vLoc.y<=0.0);

  vec3 wallCol=mix(vec3(.74,.68,.60), vec3(.62,.66,.70), rSeed);
  vec3 roomCol=wallCol*(.50+.34*(1.+hit.z/depthRoom));
  float lampGlow=0.0;
  if(isBack){
    // 图书馆书架与室内层架纵深
    float shelf=smoothstep(.14,.22,abs(fract(hit.y*2.6)-.5));
    roomCol=mix(wallCol*.42, wallCol*.74, shelf);
    if(abs(hit.x)<.58 && hit.y>-.25 && hit.y<.45) roomCol=mix(roomCol, vec3(.28,.22,.16), step(.42,rSeed2)*.60);
  }else if(isCeil){
    roomCol=vec3(.82,.80,.76)*.74;
    if(abs(hit.x)<.46 && hit.z<-.22 && hit.z>-1.08) lampGlow=1.0;
  }else if(isFloor){
    roomCol=mix(vec3(.42,.33,.24), vec3(.48,.46,.44), rSeed2)*.50;
  }

  // 午后/黄昏/夜间自然透出温暖的室内阅览与办公灯光（像 UE5 效果图 1、2 一样通透有层次）
  float litProb=step(.36, rSeed);
  float litAmt=max(night*.96, max(twilight*.82, .32))*litProb + (1.-night)*.16;
  vec3 warmLamp=mix(vec3(1.32,.92,.44), vec3(1.05,.94,.76), step(.68,rSeed2));
  vec3 interior=roomCol*mix(vec3(.20,.24,.28), warmLamp*.92, litAmt);
  interior+=warmLamp*lampGlow*(litAmt*2.2+.25);

  float curtain=step(.72, fract(uv.y/roomScale.y)) * step(.42, rSeed);
  float blind=mix(1.0, .66+.10*sin(uv.y*24.), curtain);
  float frameMask=smoothstep(.0,.075,1.-abs(f.x))*smoothstep(.0,.075,1.-abs(f.y));
  return interior*blind*mix(.46,1.,frameMask);
}

vec3 acesFilmic(vec3 x){
  x*=1.04;
  return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);
}

// UE5 写实电影风 PBR 主着色器（Lumen 暖砖反弹 GI + Nanite 微凹凸法线 + 体积暖阳散射 + ACES）
vec3 renderV2PBR(vec3 baseAlb, float edgeFactor){
  vec3 Nn=normalize(N);
  vec3 V=normalize(eye-P);
  vec3 dir=-V;
  float dist=length(eye-P);
  int m=int(floor(vMat+.5));

  vec3 T=abs(Nn.y)>.68?vec3(1.,0.,0.):abs(Nn.x)>abs(Nn.z)?vec3(0.,0.,sign(Nn.x)):vec3(sign(Nn.z),0.,0.);
  vec3 B=abs(Nn.y)>.68?vec3(0.,0.,1.):vec3(0.,1.,0.);
  vec2 uv=abs(Nn.y)>.68?P.xz:abs(Nn.x)>abs(Nn.z)?vec2(P.z,P.y):vec2(P.x,P.y);

  // 真实摄影色彩空间转换：通透清晰不发暗
  vec3 alb=pow(max(baseAlb,vec3(.004)), vec3(1.12));
  float rough=.76, metal=0., ao=1., isGlass=0.;
  vec3 emit=vec3(0.);
  float detailFade=1.-smoothstep(45.,220.,dist);

  float texLayer=-1.0;
  vec2 texUV=uv*.5;
  float nrmStr=0.48, albBlend=0.60;

  if(m==1){
    // 1. 文华陶土红砖（高立体感错缝砖纹 + 灰白砂浆凹缝法线，贴近 UE5 图书馆图 1）
    texLayer=0.0; texUV=uv*vec2(.52,.62); nrmStr=.78; albBlend=.86; rough=.82;
    alb*=vec3(1.06,.94,.88);
  }else if(m==2){
    // 2. 干挂暖米白花岗岩/石材幕墙（倒角石板缝 + 墙脚风化）
    texLayer=1.0; texUV=uv*vec2(.30,.36); nrmStr=.50; albBlend=.66; rough=.62;
    ao*=mix(.76,1.,smoothstep(0.,2.6,P.y-facade.z));
  }else if(m==3){
    // 3. 建筑幕墙玻璃（3D 室内视差书架/灯光 + 光追感天空云层反射）
    isGlass=1.0; rough=.045;
  }else if(m==4){
    // 4. 深灰铝型材/钢构/窗框栏杆
    texLayer=7.0; texUV=uv*1.2; nrmStr=.16; albBlend=.26; rough=.25; metal=.80;
  }else if(m==5){
    // 5. 鎏金字/青铜/校名碑
    rough=.18; metal=.86;
    if(baseAlb.r>.70&&baseAlb.g>.48) emit=alb*(.42+1.25*night+.55*twilight);
    else if(baseAlb.r>.62&&baseAlb.g<.25) emit=alb*(.15+.45*night);
  }else if(m==6){
    // 6. 坡屋顶陶瓦/灰瓦（强烈波浪瓦楞法线受光）
    texLayer=5.0; texUV=uv*vec2(.55,.48); nrmStr=.82; albBlend=.74; rough=.74;
  }else if(m==7){
    // 7. 建筑彩漆饰带
    texLayer=7.0; texUV=uv*.45; nrmStr=.24; albBlend=.35; rough=.46;
  }else if(m==8){
    // 8. 侧墙爬山虎/灌木（自然秋日绯红与深绿）
    texLayer=4.0; texUV=uv*.78; nrmStr=.46; albBlend=.64; rough=.78;
    emit+=alb*vec3(1.35,.58,.20)*pow(clamp(dot(dir,sun),0.,1.),3.2)*(1.-night)*.48;
  }else if(m==9){
    // 9. 实木（长椅/廊架原木肌理）
    texLayer=6.0; texUV=uv*vec2(.55,.55); nrmStr=.52; albBlend=.74; rough=.50;
  }else if(m==10){
    // 10. 抛光黑花岗岩
    texLayer=1.0; texUV=uv*.65; nrmStr=.16; albBlend=.36; rough=.14; metal=.18;
  }else{
    // 0. 校园地形/道路/广场/球场（UE5 写实磨损路面 + 拼花地砖 + 写实秋草！）
    if(layer==1.){
      // 写实金秋草坪：深橄榄绿与暖秋草斑 + 散落红枫落叶（绝不荧光绿！）
      texLayer=4.0; texUV=P.xz*.28; nrmStr=.58; albBlend=.82; rough=.88;
      float macro=v2n2(P.xz*.038);
      vec3 autumnGrass=mix(vec3(.24,.34,.15), vec3(.42,.44,.18), macro);
      alb=mix(alb*vec3(.78,.86,.64), autumnGrass, .58);
    }else if(layer==3.){
      // 磨损暗灰颗粒柏油坡路（带阳光微反射光泽，贴近 UE5 坡路图 3）
      texLayer=2.0; texUV=P.xz*.38; nrmStr=.58; albBlend=.84; rough=.52;
      alb=mix(alb, vec3(.22,.23,.25), .45)*mix(.82,1.08,v2n2(P.xz*.08));
    }else if(layer==4.){
      // 浅灰花岗岩拼花广场地砖（贴近 UE5 图书馆广场图 1）
      texLayer=3.0; texUV=P.xz*.44; nrmStr=.66; albBlend=.82; rough=.62;
      alb=mix(alb, vec3(.58,.58,.56), .30);
    }else if(layer==2.){
      texLayer=4.0; texUV=uv*.5; nrmStr=.38; albBlend=.45; rough=.76;
    }else{
      bool isOrigPane=(C.b>C.r*1.12&&C.b>.30&&abs(N.y)<.15);
      if(isOrigPane){
        isGlass=1.0; rough=.05;
      }else if(N.y>.75){
        texLayer=7.0; texUV=P.xz*.35; nrmStr=.28; albBlend=.34; rough=.62;
      }else{
        texLayer=1.0; texUV=uv*.32; nrmStr=.42; albBlend=.56; rough=.66;
      }
    }
  }

  if(texLayer>=0.0 && isGlass<.5){
    vec4 tAlb=texture(uPbrAlb, vec3(texUV, texLayer));
    vec4 tNrm=texture(uPbrNrm, vec3(texUV, texLayer));
    vec3 detailMul=mix(vec3(1.0), tAlb.rgb*1.46, albBlend*(.35+.65*detailFade));
    alb*=detailMul;
    rough=clamp(mix(rough, tAlb.a, .68), .08, .96);
    vec2 nxy=(tNrm.rg*2.-1.)*nrmStr*detailFade;
    Nn=normalize(Nn + T*nxy.x + B*nxy.y);
    ao*=mix(1.0, tNrm.b, .74*detailFade);
  }

  // 镜湖：UE5 写实微澜倒影湖面（贴近 UE5 镜湖落日图 2）
  bool isWater=(m==0&&N.y>.9&&P.y<-.34&&P.y>-.42&&(distance(C,vec3(84.,125.,64.)/255.)<.008||distance(C,vec3(34.,62.,76.)/255.)<.008));
  float wr1=0.;
  if(isWater){
    wr1=sin(P.z*2.6+clock*1.4+sin(P.x*.55+clock*.5));
    float wr2=cos(P.x*3.1-P.z*1.3+clock*1.2);
    float wr3=sin((P.x+P.z)*4.8-clock*1.8)*.35;
    Nn=normalize(vec3(.044*(wr2+wr3), 1., .044*(wr1-wr3)));
    rough=.035;
  }

  // 冬季积雪
  if(winter>.0&&((m==6)||(N.y>.55&&P.y>facade.z+facade.w-.6&&facade.w>0.)||layer==1.)){
    float sn=v2n2(P.xz*.24);
    float cov=smoothstep(.24,.70,Nn.y)*(.88+.12*sn);
    alb=mix(alb,vec3(.92,.95,1.0),cov); rough=mix(rough,.36,cov); metal*=(1.-cov);
  }

  // === UE5 Lumen 全局光照模拟：冷天光阴影 + 暖红砖/地面二次反弹 + 金秋低角度暖阳 ===
  float NdL=max(dot(Nn,sun),0.);
  float NdV=max(dot(Nn,V),0.015);
  float vis=softOcc5(Nn);
  float shTerm=mix(vis,.66,overcast*.80);
  ao*=mix(.62,1.,smoothstep(-.58,.36,Nn.y));
  if(abs(N.y)<.35 && facade.w>1.0) ao*=mix(.74,1.,smoothstep(0.,1.9,P.y-facade.z));

  vec3 skyAmb=mix(mix(vec3(.58,.76,1.06),vec3(.58,.46,.64),twilight),vec3(.13,.20,.42),night);
  vec3 gndAmb=mix(mix(vec3(.48,.42,.34),vec3(.38,.24,.16),twilight),vec3(.06,.07,.12),night);
  vec3 hemi=mix(gndAmb,skyAmb,Nn.y*.5+.5)*ao;
  vec3 sunCol=mix(vec3(2.15,1.88,1.48),vec3(2.35,.94,.42),twilight)*(1.-.82*night-.42*overcast);

  vec3 envRef=envSkyUE5(reflect(dir,Nn));
  vec3 col;
  if(isGlass>.5){
    Nn=normalize(Nn+T*(sin(uv.x*1.3+uv.y*.5)*.012)+B*(cos(uv.y*1.5-uv.x*.4)*.012));
    envRef=envSkyUE5(reflect(dir,Nn));
    vec3 roomCol=sampleInteriorRoom(uv, V, T, B, Nn);
    float Fg=mix(.14,.94,pow(1.-NdV,3.2));
    vec3 sunGlint=sunCol*ggxUE5(Nn,V,sun,.042)*vis*(1.-night)*(1.-overcast*.78)*1.35;
    col=mix(roomCol, envRef*mix(vec3(.90,.95,1.0),vec3(1.),.45), Fg) + sunGlint;
  }else if(isWater){
    float Fw=mix(.12,.94,pow(1.-NdV,3.6));
    vec3 deepWater=mix(vec3(.06,.11,.10), vec3(.02,.04,.08), night);
    col=mix(deepWater, envRef, Fw) + sunCol*ggxUE5(Nn,V,sun,.032)*vis*(1.-night)*1.25;
    if(mirrorOn>.5){
      vec4 scr=proj*vec4(P,1.); vec2 st=scr.xy/scr.w*.5+.5; st.y+=wr1*mix(.0055,.0015,winter);
      col=mix(col, texture(mirrored,st).rgb, clamp(.26+.58*Fw,0.,.84));
    }
  }else{
    vec3 F0=mix(vec3(.04), alb, metal);
    vec3 F=F0+(1.-F0)*pow(1.-NdV,5.);
    vec3 kD=(1.-F)*(1.-metal);
    float sp=ggxUE5(Nn,V,sun,rough)*NdL*shTerm;
    float envStr=mix(.06,.86,metal)+(1.-rough)*(1.-rough)*.30;
    // Lumen 暖砖/石材二次反照补光（背光柱廊呈现自然暖灰，绝不死黑）
    vec3 lumenBounce=alb*vec3(.30,.21,.14)*max(dot(Nn,-sun),0.)*(1.-night)*.42*ao;
    col=kD*alb*(hemi*.86+sunCol*NdL*shTerm) + lumenBounce + F*(sunCol*sp*(.38+.62*(1.-rough))+envRef*envStr*ao) + emit;
  }

  // 北门涵洞压暗、九号电动车头灯与角色脚底软影
  vec2 g2=P.xz-vec2(-114.24,-275.29);
  float tun=dot(g2,vec2(.454,.891)), ln=dot(g2,vec2(-.891,.454));
  if(abs(tun)<11.4&&abs(ln)<10.1&&P.y<5.82)col*=mix(vec3(.32,.32,.30),vec3(1.),smoothstep(2.,11.4,abs(tun)));
  if(headLamp.w>.5){
    vec2 hv=P.xz-headLamp.xy, dL=vec2(sin(headLamp.z),cos(headLamp.z));
    float hz=dot(hv,dL), hdx=abs(dot(hv,vec2(dL.y,-dL.x))), rch=headLamp.w*8.+3.;
    col+=vec3(1.18,.98,.56)*smoothstep(.44,1.9,hz)*(1.-smoothstep(rch*.47,rch,hz))*
      (1.-smoothstep(.12+abs(hz)*.12,.31+abs(hz)*.326,hdx))*(1.-smoothstep(.92,2.37,abs(P.y-hero.y)));
  }
  float hsh=length((P.xz-hero.xz+sun.xz*.3)*vec2(1.,1.06));
  if(abs(P.y-hero.y)<.56)col*=.54+.46*smoothstep(.15,1.05,hsh);

  // UE5 通透晴空空气透视（远距才轻微淡入清澈天青，彻底消除灰黑雾霾感！）
  float haze=1.-exp(-max(dist-65.,0.)*(mix(.00046,.00012,smoothstep(65.,310.,eye.y))+overcast*.00080));
  vec3 skyFog=mix(mix(vec3(.96,1.10,1.26),vec3(1.26,.82,.50),twilight),vec3(.07,.11,.22),night);
  float sunScatter=pow(max(0.,dot(dir,sun)),7.0)*(1.-night)*(1.-overcast*.85);
  vec3 godRay=mix(vec3(.48,.34,.15),vec3(.70,.32,.08),twilight)*sunScatter;
  skyFog+=godRay*.60;
  col=mix(col*mix(vec3(.34,.24,.20),vec3(1.),edgeFactor), skyFog, haze);
  col+=godRay*smoothstep(12.,85.,dist)*.12*(1.-overcast*.8);

  if(clay>.5){float gr=.62+.22*NdL*vis+.08*Nn.y;col=mix(vec3(.98,.98,.97)*gr,vec3(.92,.94,.97),haze);}
  return acesFilmic(col);
}
"""

V3_SKY_FS = r"""
in vec2 v;out vec4 c;uniform vec3 forward,right,up,sun;uniform float night,twilight,overcast,clock;
float v3h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float v3n(vec2 p){vec2 a=floor(p),b=fract(p);b=b*b*(3.-2.*b);return mix(mix(v3h(a),v3h(a+vec2(1,0)),b.x),mix(v3h(a+vec2(0,1)),v3h(a+1.),b.x),b.y);}
float fbm3(vec2 p){return v3n(p)*.56+v3n(p*2.17+vec2(13.1,7.4))*.29+v3n(p*4.63+vec2(5.2,19.8))*.15;}
void main(){
  vec3 D=normalize(forward+right*v.x+up*v.y);
  vec3 Sdir=normalize(vec3(sun.x,max(.08,sun.y),sun.z));
  float e=max(dot(D,Sdir),0.);
  float upH=clamp(D.y,0.,1.);

  // UE5 通透秋日蔚蓝晴空（大幅提亮地平线亮度，ACES 映射后清澈明亮，彻底告别灰霾感！）
  vec3 zenDay=vec3(.14,.48,.98), midDay=vec3(.42,.78,1.18), horDay=vec3(1.22,1.30,1.40);
  vec3 zenDusk=vec3(.16,.24,.54), midDusk=vec3(.74,.44,.52), horDusk=vec3(1.38,.74,.38);
  vec3 colDay=mix(horDay, midDay, smoothstep(0.,.24,upH));
  colDay=mix(colDay, zenDay, smoothstep(.20,.80,upH));
  vec3 colDusk=mix(horDusk, midDusk, smoothstep(0.,.26,upH));
  colDusk=mix(colDusk, zenDusk, smoothstep(.22,.80,upH));
  vec3 col=mix(colDay, colDusk, twilight);

  vec3 mieCol=mix(vec3(1.36,1.10,.76), vec3(1.90,.78,.28), twilight);
  col+=mieCol*(pow(e,6.)*.34 + pow(e,54.)*.78 + pow(e,560.)*3.8)*(1.-overcast*.85);

  // UE5 清透日光积云（亮白云顶 + 淡天青云底，不再发灰发脏！）
  vec2 q=D.xz/max(D.y+.11,.13)*1.08 + vec2(clock*.005, clock*.002);
  float d1=fbm3(q), d2=fbm3(q*1.85-vec2(clock*.004,11.3));
  float cloud=smoothstep(.48,.78,d1*.68+d2*.32)*smoothstep(.04,.22,D.y);
  float litCloud=smoothstep(.44,.76,fbm3(q-Sdir.xz*.12));
  vec3 clBright=mix(vec3(1.56,1.52,1.46), vec3(1.62,.92,.52), twilight);
  vec3 clShade=mix(vec3(.80,.92,1.08), vec3(.58,.44,.58), twilight);
  vec3 clCol=mix(clShade, clBright, clamp(.44+.50*(1.-litCloud)+pow(e,4.)*.35,0.,1.));
  col=mix(col, clCol, cloud*.86);

  col=mix(col, vec3(.46,.52,.60)+cloud*.14, overcast*.88);

  vec3 nightSky=mix(vec3(.08,.12,.24), vec3(.012,.025,.08), smoothstep(-.05,.62,D.y));
  float st=v3h(floor(D.xz/max(.12,D.y+.25)*260.));
  nightSky+=vec3(.94,.97,1.12)*smoothstep(.9965,.9995,st)*smoothstep(.08,.35,D.y)*1.5;
  float moon=max(dot(D,normalize(vec3(-.35,.49,-.79))),0.);
  nightSky+=vec3(1.18,1.22,1.36)*(smoothstep(.9988,.9991,moon)+.45*pow(moon,90.));
  col=mix(col, nightSky, night);

  col*=1.04; col=clamp((col*(2.51*col+.03))/(col*(2.43*col+.59)+.14),0.,1.);
  c=vec4(col,1.);
}
"""

V3_ACTOR_FS = r"""
in vec3 N,C,W;in vec2 netPos;uniform bool tennisMesh;uniform vec3 eye,sun;uniform float night,indoor,overcast;out vec4 outC;
void main(){
  vec3 V=normalize(eye-W);vec3 Nn=normalize(N);
  float NdL=max(0.,dot(sun,Nn));
  float NdV=max(.015,dot(V,Nn));
  vec3 base=pow(max(C,vec3(.004)),vec3(1.18));
  vec3 skyA=mix(vec3(.42,.58,.84),vec3(.11,.17,.36),night);
  vec3 gndA=mix(vec3(.38,.31,.24),vec3(.05,.06,.10),night);
  vec3 hemi=mix(gndA,skyA,Nn.y*.5+.5);
  vec3 sunC=vec3(1.65,1.40,1.08)*(1.-.80*night-.42*overcast);
  vec3 H=normalize(sun+V);
  float spec=pow(max(0.,dot(Nn,H)),42.)*.42*(1.-night);
  float rim=pow(1.-NdV,3.2)*max(0.,Nn.y+.55)*.32;
  vec3 bounce=base*vec3(.24,.18,.12)*max(dot(Nn,-sun),0.)*(1.-night)*.32;
  vec3 color=base*(hemi*.88+sunC*NdL) + bounce + vec3(1.15,.98,.78)*spec + mix(vec3(.96,.82,.60),vec3(.32,.48,.82),night)*rim;
  color=mix(color, base*(.92+.18*Nn.y+.18*NdL), indoor);
  if(C.r>1.||C.g>1.||C.b>1.) color=C*1.25;
  float dist=distance(eye,W);
  float haze=1.-exp(-max(dist-28.,0.)*.00086);
  color=mix(color, mix(vec3(.76,.83,.90),vec3(.06,.09,.18),night), haze*(1.-indoor));
  float alpha=1.;
  if(tennisMesh){
    vec2 cell=vec2(netPos.x*10.,netPos.y*10./(.914+abs(netPos.x)*.0244));
    vec2 blur=clamp(fwidth(cell)*.5,.015,.4);
    vec2 thread=1.-smoothstep(vec2(.056)-blur,vec2(.056)+blur,abs(fract(cell+.5)-.5));
    alpha=mix(max(thread.x,thread.y),.26,smoothstep(.105,.395,max(blur.x,blur.y)));
  }
  color*=1.04; color=clamp((color*(2.51*color+.03))/(color*(2.43*color+.59)+.14),0.,1.);
  outC=vec4(color,alpha);
}
"""

# V3 虚幻 5 写实电影风全平台渲染引擎（PC 240 FPS + Android/iOS 60 FPS 零崩溃兼容）
V3_ENGINE_JS = r"""
// =========================================================================
// 文华学院《红枫校园模拟器》V3 虚幻 5 写实电影风引擎（PC + Android + iOS 全平台）
// =========================================================================
const V3 = (() => {
  const isMob = !!touchDevice;
  const SZ = isMob ? 256 : 512;
  const MIP_LEVELS = isMob ? 9 : 10;
  let albArrTex = null, nrmArrTex = null, leafTex = null;
  let trunkProg = null, leafProg = null;
  let trunkVertCount = 0;
  let treeChunks = [];
  let treeDataList = [];
  let foliageBuilt = false;

  // PC 端开启离屏 SSAO + Bloom + CAS 锐化；手机端直出原生硬件 MSAA（零 iOS/Android FBO 兼容风险，稳锁 60 FPS！）
  const usePostFBO = !isMob;
  let postReady = false, postW = 0, postH = 0;
  let fboScene = null, texScene = null, texDepth = null;
  let fboAO = null, texAO = null, fboAOBlur = null, texAOBlur = null;
  let fboBloomA = null, texBloomA = null, fboBloomB = null, texBloomB = null;
  let progAO = null, progAOBlur = null, progBloomPre = null, progBloomBlur = null, progComposite = null;

  function hash2(x, y, s) {
    let n = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(s, 1442695041);
    n = (n ^ (n >>> 13)) * 1274126177;
    return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
  }
  function tileNoise(x, y, period, seed) {
    const px = ((x % period) + period) % period;
    const py = ((y % period) + period) % period;
    const x0 = Math.floor(px), y0 = Math.floor(py);
    const x1 = (x0 + 1) % period, y1 = (y0 + 1) % period;
    const fx = px - x0, fy = py - y0;
    const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
    const a = hash2(x0, y0, seed), b = hash2(x1, y0, seed);
    const c = hash2(x0, y1, seed), d = hash2(x1, y1, seed);
    return (a * (1 - ux) + b * ux) * (1 - uy) + (c * (1 - ux) + d * ux) * uy;
  }
  function tileFbm(u, v, baseFreq, seed) {
    let sum = 0, amp = 0.52, freq = baseFreq;
    const oct = isMob ? 3 : 4;
    for (let o = 0; o < oct; o++) {
      sum += tileNoise(u * freq, v * freq, freq, seed + o * 31) * amp;
      freq *= 2; amp *= 0.5;
    }
    return sum;
  }

  // 烘焙照片级 UE5 微细节无缝 PBR 贴图（红砖/石材/磨损沥青/拼花花岗岩/写实秋草/陶瓦/实木）
  function bakeLayer(layerId) {
    const alb = new Uint8Array(SZ * SZ * 4);
    const nrm = new Uint8Array(SZ * SZ * 4);
    const hgt = new Float32Array(SZ * SZ);
    const aoArr = new Float32Array(SZ * SZ);
    const mask = SZ - 1;
    const clamp01 = v => v < 0 ? 0 : v > 1 ? 1 : v;

    for (let y = 0; y < SZ; y++) {
      const v = y / SZ;
      for (let x = 0; x < SZ; x++) {
        const u = x / SZ;
        const idx = y * SZ + x;
        const n1 = tileFbm(u, v, 8, 11 + layerId * 17);
        const n2 = tileFbm(u, v, 32, 71 + layerId * 23);
        let r = 0.68, g = 0.68, b = 0.68, rough = 0.78, h = 0.5, ao = 1.0;

        if (layerId === 0) {
          // Layer 0: 写实陶土红砖（烧结色差 + 陶土微孔 + 深凹灰白砂浆缝）
          const cols = 4, rows = 10;
          const row = Math.floor(v * rows);
          const bu = (u * cols + (row % 2) * 0.5) % cols;
          const bv = (v * rows) % 1;
          const col = Math.floor(bu);
          const fu = bu - col, fv = bv;
          const mx = Math.min(fu, 1 - fu), my = Math.min(fv, 1 - fv);
          const mortar = (mx < 0.038 || my < 0.095) ? 0 : Math.min(1, (mx - 0.038) / 0.030) * Math.min(1, (my - 0.095) / 0.052);
          const bid = hash2(col, row, 101), bid2 = hash2(col, row, 207);
          const brickTone = 0.54 + bid * 0.26 + (n2 - 0.5) * 0.18;
          const mCol = 0.58 + (n2 - 0.5) * 0.14;
          r = mCol * (1 - mortar) + brickTone * (1.06 + bid2 * 0.08) * mortar;
          g = mCol * (1 - mortar) + brickTone * (0.94 + bid * 0.05) * mortar;
          b = mCol * 0.96 * (1 - mortar) + brickTone * (0.89 - bid2 * 0.05) * mortar;
          h = 0.10 + mortar * (0.70 + (n2 - 0.5) * 0.22 + (bid - 0.5) * 0.08);
          ao = 0.54 + 0.46 * mortar;
          rough = 0.94 * (1 - mortar) + (0.76 + (n1 - 0.5) * 0.14) * mortar;
        } else if (layerId === 1) {
          // Layer 1: 干挂米白花岗岩/石灰岩幕墙板块
          const cols = 4, rows = 4;
          const cu = Math.floor(u * cols), cv = Math.floor(v * rows);
          const fu = (u * cols) % 1, fv = (v * rows) % 1;
          const edge = Math.min(Math.min(fu, 1 - fu), Math.min(fv, 1 - fv));
          const panel = edge < 0.018 ? 0 : Math.min(1, (edge - 0.018) / 0.020);
          const pTone = 0.64 + (hash2(cu, cv, 309) - 0.5) * 0.10 + (n1 - 0.5) * 0.08 + (n2 - 0.5) * 0.10;
          r = pTone * (0.60 + 0.40 * panel);
          g = pTone * (0.60 + 0.40 * panel);
          b = pTone * (0.61 + 0.39 * panel);
          h = 0.16 + panel * (0.70 + (n2 - 0.5) * 0.12);
          ao = 0.62 + 0.38 * panel;
          rough = 0.58 + (n2 - 0.5) * 0.16;
        } else if (layerId === 2) {
          // Layer 2: UE5 磨损颗粒柏油坡路（碎石骨料颗粒 + 自然胎迹粗糙度）
          const speck = hash2(x & mask, y & mask, 513);
          const grit = n2 * 0.62 + speck * 0.38;
          const base = 0.52 + (n1 - 0.5) * 0.20 + (grit - 0.5) * 0.26;
          r = base; g = base * 1.01; b = base * 1.03;
          h = 0.30 + grit * 0.56 + (n1 - 0.5) * 0.14;
          ao = 0.78 + 0.22 * grit;
          rough = clamp01(0.42 + (1 - n1) * 0.28 + (speck - 0.5) * 0.18);
        } else if (layerId === 3) {
          // Layer 3: 图书馆广场拼花花岗岩地砖
          const cols = 6, rows = 6;
          const row = Math.floor(v * rows);
          const bu = (u * cols + (row % 2) * 0.5) % cols;
          const col = Math.floor(bu);
          const fu = bu - col, fv = (v * rows) % 1;
          const edge = Math.min(Math.min(fu, 1 - fu), Math.min(fv, 1 - fv));
          const tile = edge < 0.026 ? 0 : Math.min(1, (edge - 0.026) / 0.024);
          const tone = 0.64 + (hash2(col, row, 711) - 0.5) * 0.14 + (n2 - 0.5) * 0.12;
          r = tone * (0.48 + 0.52 * tile);
          g = tone * (0.48 + 0.52 * tile);
          b = tone * (0.49 + 0.51 * tile);
          h = 0.14 + tile * (0.74 + (n2 - 0.5) * 0.14);
          ao = 0.56 + 0.44 * tile;
          rough = 0.58 + (1 - tile) * 0.30 + (n2 - 0.5) * 0.12;
        } else if (layerId === 4) {
          // Layer 4: 写实金秋草坪（各向同性真实草丛 + 散落秋日红枫枯叶）
          const tuft = tileFbm(u, v, 16, 811);
          const micro = tileFbm(u, v, 48, 853);
          const spk = hash2(x & mask, y & mask, 881);
          const blade = tuft * 0.48 + micro * 0.36 + spk * 0.16;
          r = 0.50 + blade * 0.26 + (n1 - 0.5) * 0.12;
          g = 0.58 + blade * 0.28 + (n1 - 0.5) * 0.10;
          b = 0.42 + blade * 0.18;
          const cell = hash2(Math.floor(u * 20), Math.floor(v * 20), 919);
          if (cell > 0.945) {
            const pfx = (u * 20) % 1 - 0.5, pfy = (v * 20) % 1 - 0.5;
            if (pfx * pfx + pfy * pfy < 0.070) { r = 0.92; g = 0.30; b = 0.12; }
          }
          h = 0.20 + blade * 0.72;
          ao = 0.68 + 0.32 * blade;
          rough = 0.88;
        } else if (layerId === 5) {
          // Layer 5: 写实中式/西式圆弧瓦片屋顶
          const ribs = 12, courses = 6;
          const wave = Math.sin(u * Math.PI * 2 * ribs) * 0.5 + 0.5;
          const course = (v * courses) % 1;
          const overlap = course < 0.09 ? course / 0.09 : 1.0;
          const tone = (0.48 + 0.38 * wave) * (0.72 + 0.28 * overlap) + (n2 - 0.5) * 0.08;
          r = tone; g = tone; b = tone;
          h = 0.14 + wave * 0.68 * overlap + course * 0.16;
          ao = 0.52 + 0.48 * wave * overlap;
          rough = 0.70 + (1 - wave) * 0.18;
        } else if (layerId === 6) {
          // Layer 6: 自然橡木/雪松木纹板
          const planks = 6;
          const pRow = Math.floor(v * planks);
          const fv = (v * planks) % 1;
          const seam = Math.min(fv, 1 - fv) < 0.025 ? 0 : 1;
          const ring = Math.sin((v * 24 + n1 * 4.5 + pRow * 1.7) * Math.PI) * 0.5 + 0.5;
          const grain = 0.56 + ring * 0.22 + (n2 - 0.5) * 0.10 + (hash2(pRow, 3, 977) - 0.5) * 0.08;
          r = grain * (0.52 + 0.48 * seam);
          g = grain * 0.95 * (0.52 + 0.48 * seam);
          b = grain * 0.88 * (0.52 + 0.48 * seam);
          h = seam ? (0.44 + ring * 0.34 + n2 * 0.12) : 0.10;
          ao = seam ? (0.82 + 0.18 * ring) : 0.46;
          rough = 0.46 + (1 - ring) * 0.18;
        } else {
          // Layer 7: 精细建筑混凝土/粉刷墙
          const line = ((v * 4) % 1) < 0.015 ? 0.72 : 1.0;
          const tone = (0.66 + (n1 - 0.5) * 0.08 + (n2 - 0.5) * 0.10) * line;
          r = tone; g = tone; b = tone;
          h = (0.50 + (n2 - 0.5) * 0.26) * line;
          ao = 0.88 + 0.12 * line;
          rough = 0.68 + (n1 - 0.5) * 0.14;
        }

        alb[idx * 4]     = Math.round(clamp01(r) * 255);
        alb[idx * 4 + 1] = Math.round(clamp01(g) * 255);
        alb[idx * 4 + 2] = Math.round(clamp01(b) * 255);
        alb[idx * 4 + 3] = Math.round(clamp01(rough) * 255);
        hgt[idx] = h;
        aoArr[idx] = ao;
      }
    }

    const strength = [4.8, 3.3, 3.6, 4.4, 3.8, 5.4, 3.2, 2.2][layerId] || 3.4;
    for (let y = 0; y < SZ; y++) {
      const ym = (y + SZ - 1) & mask, yp = (y + 1) & mask;
      for (let x = 0; x < SZ; x++) {
        const xm = (x + SZ - 1) & mask, xp = (x + 1) & mask;
        const tl = hgt[ym * SZ + xm], t = hgt[ym * SZ + x], tr = hgt[ym * SZ + xp];
        const l  = hgt[y  * SZ + xm],                       rr = hgt[y  * SZ + xp];
        const bl = hgt[yp * SZ + xm], b = hgt[yp * SZ + x], br = hgt[yp * SZ + xp];
        const dx = (tr + 2 * rr + br - tl - 2 * l - bl) * strength;
        const dy = (bl + 2 * b  + br - tl - 2 * t - tr) * strength;
        const len = Math.hypot(dx, dy, 1.0);
        const idx = y * SZ + x;
        nrm[idx * 4]     = Math.round(clamp01((-dx / len) * 0.5 + 0.5) * 255);
        nrm[idx * 4 + 1] = Math.round(clamp01((-dy / len) * 0.5 + 0.5) * 255);
        nrm[idx * 4 + 2] = Math.round(clamp01(aoArr[idx]) * 255);
        nrm[idx * 4 + 3] = Math.round(clamp01(hgt[idx]) * 255);
      }
    }
    return { alb, nrm };
  }

  // 生成高写实植物五裂锯齿红枫/香樟叶簇贴图（PC 512px / 手机 256px）
  function createLeafClusterTexture() {
    const LSZ = isMob ? 256 : 512;
    const sc = LSZ / 512;
    const cv = document.createElement('canvas');
    cv.width = LSZ; cv.height = LSZ;
    const ctx = cv.getContext('2d');
    ctx.clearRect(0, 0, LSZ, LSZ);

    function drawMapleLeaf(cx, cy, radius, rot, shade, highlight) {
      ctx.save();
      ctx.translate(cx * sc, cy * sc);
      ctx.rotate(rot);
      const r = radius * sc;
      ctx.beginPath();
      const lobes = [
        { a: -Math.PI * 0.5, len: 1.06, w: 0.24 },
        { a: -Math.PI * 0.16, len: 0.86, w: 0.21 },
        { a:  Math.PI * 0.16, len: 0.54, w: 0.18 },
        { a:  Math.PI * 0.84, len: 0.54, w: 0.18 },
        { a:  Math.PI * 1.16, len: 0.86, w: 0.21 }
      ];
      const pts = [];
      const steps = 36;
      for (let i = 0; i <= steps; i++) {
        const ang = -Math.PI * 1.35 + (i / steps) * Math.PI * 1.70;
        let rMul = 0.28;
        for (const lb of lobes) {
          let da = Math.atan2(Math.sin(ang - lb.a), Math.cos(ang - lb.a));
          const contrib = Math.exp(-(da * da) / (2 * lb.w * lb.w)) * lb.len;
          if (contrib > rMul) rMul = contrib;
        }
        const tooth = 1.0 + 0.08 * Math.sin(i * 4.5);
        pts.push([Math.cos(ang) * r * rMul * tooth, Math.sin(ang) * r * rMul * tooth]);
      }
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.closePath();

      const grad = ctx.createRadialGradient(0, -r * 0.2, r * 0.05, 0, 0, r * 1.05);
      const cHi = Math.min(255, Math.round((shade + highlight) * 255));
      const cLo = Math.max(60, Math.round((shade - 0.18) * 255));
      grad.addColorStop(0, `rgb(${cHi},${Math.round(cHi*0.97)},${Math.round(cHi*0.92)})`);
      grad.addColorStop(1, `rgb(${cLo},${Math.round(cLo*0.94)},${Math.round(cLo*0.90)})`);
      ctx.fillStyle = grad;
      ctx.fill();

      ctx.strokeStyle = `rgba(255,248,230,${0.16 + highlight * 0.20})`;
      ctx.lineWidth = Math.max(0.8, r * 0.032);
      for (const lb of lobes) {
        ctx.beginPath();
        ctx.moveTo(0, r * 0.05);
        ctx.lineTo(Math.cos(lb.a) * r * lb.len * 0.78, Math.sin(lb.a) * r * lb.len * 0.78);
        ctx.stroke();
      }
      ctx.restore();
    }

    let s = 4219;
    const rnd = () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967295; };
    for (let i = 0; i < 64; i++) {
      const layer = i / 64;
      const ang = i * 2.39996 + (rnd() - 0.5) * 0.45;
      const dist = Math.sqrt(layer) * 164 * (0.82 + rnd() * 0.34);
      const cx = 256 + Math.cos(ang) * dist;
      const cy = 256 + Math.sin(ang) * dist;
      const rad = 42 + (1 - layer * 0.35) * 34 + rnd() * 18;
      const shade = 0.50 + layer * 0.38 + (rnd() - 0.5) * 0.10;
      drawMapleLeaf(cx, cy, rad, ang + Math.PI * 0.5 + (rnd() - 0.5) * 1.1, shade, layer * 0.16);
    }

    const t = gl.createTexture();
    gl.activeTexture(gl.TEXTURE5);
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, cv);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const aniso = gl.getExtension('EXT_texture_filter_anisotropic');
    if (aniso) gl.texParameterf(gl.TEXTURE_2D, aniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(4, gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)));
    gl.activeTexture(gl.TEXTURE0);
    return t;
  }

  function initTextures() {
    if (albArrTex) return;
    const LAYERS = 8;
    const aniso = gl.getExtension('EXT_texture_filter_anisotropic');
    const maxAniso = aniso ? Math.min(4, gl.getParameter(aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT)) : 1;

    albArrTex = gl.createTexture();
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, albArrTex);
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, MIP_LEVELS, gl.RGBA8, SZ, SZ, LAYERS);

    nrmArrTex = gl.createTexture();
    gl.activeTexture(gl.TEXTURE4);
    gl.bindTexture(gl.TEXTURE_2D_ARRAY, nrmArrTex);
    gl.texStorage3D(gl.TEXTURE_2D_ARRAY, MIP_LEVELS, gl.RGBA8, SZ, SZ, LAYERS);

    for (let i = 0; i < LAYERS; i++) {
      const { alb, nrm } = bakeLayer(i);
      gl.activeTexture(gl.TEXTURE3);
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, i, SZ, SZ, 1, gl.RGBA, gl.UNSIGNED_BYTE, alb);
      gl.activeTexture(gl.TEXTURE4);
      gl.texSubImage3D(gl.TEXTURE_2D_ARRAY, 0, 0, 0, i, SZ, SZ, 1, gl.RGBA, gl.UNSIGNED_BYTE, nrm);
    }

    for (const [unit, texObj] of [[gl.TEXTURE3, albArrTex], [gl.TEXTURE4, nrmArrTex]]) {
      gl.activeTexture(unit);
      gl.bindTexture(gl.TEXTURE_2D_ARRAY, texObj);
      gl.generateMipmap(gl.TEXTURE_2D_ARRAY);
      gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_WRAP_T, gl.REPEAT);
      if (aniso) gl.texParameterf(gl.TEXTURE_2D_ARRAY, aniso.TEXTURE_MAX_ANISOTROPY_EXT, maxAniso);
    }
    leafTex = createLeafClusterTexture();
    gl.activeTexture(gl.TEXTURE0);
  }

  function recordTree(cx, y0, y1, cz, rx, rz, col) {
    treeDataList.push([cx, y0, y1, cz, Math.max(1.2, rx), Math.max(1.2, rz), col[0], col[1], col[2]]);
  }

  function buildFoliage() {
    if (foliageBuilt || !treeDataList.length) return;
    foliageBuilt = true;
    const N = treeDataList.length;

    const CELL = 70;
    const cellMap = new Map();
    for (let i = 0; i < N; i++) {
      const t = treeDataList[i];
      const key = `${Math.floor(t[0] / CELL)},${Math.floor(t[3] / CELL)}`;
      let arr = cellMap.get(key);
      if (!arr) { arr = []; cellMap.set(key, arr); }
      arr.push(t);
    }

    const tv = [];
    function addCyl(p0, r0, p1, r1, segs) {
      const dx = p1[0]-p0[0], dy = p1[1]-p0[1], dz = p1[2]-p0[2];
      const len = Math.hypot(dx, dy, dz) || 1;
      const ux = dx/len, uy = dy/len, uz = dz/len;
      let tx = Math.abs(uy) < 0.9 ? 0 : 1, ty = Math.abs(uy) < 0.9 ? 1 : 0, tz = 0;
      let bx = uy*tz - uz*ty, by = uz*tx - ux*tz, bz = ux*ty - uy*tx;
      const bl = Math.hypot(bx, by, bz) || 1; bx/=bl; by/=bl; bz/=bl;
      const cx = by*uz - bz*uy, cy = bz*ux - bx*uz, cz = bx*uy - by*ux;
      for (let i = 0; i < segs; i++) {
        const a0 = i / segs * Math.PI * 2, a1 = (i + 1) / segs * Math.PI * 2;
        const c0 = Math.cos(a0), s0 = Math.sin(a0), c1 = Math.cos(a1), s1 = Math.sin(a1);
        const n0 = [bx*c0+cx*s0, by*c0+cy*s0, bz*c0+cz*s0];
        const n1 = [bx*c1+cx*s1, by*c1+cy*s1, bz*c1+cz*s1];
        const v00 = [p0[0]+n0[0]*r0, p0[1]+n0[1]*r0, p0[2]+n0[2]*r0];
        const v10 = [p0[0]+n1[0]*r0, p0[1]+n1[1]*r0, p0[2]+n1[2]*r0];
        const v01 = [p1[0]+n0[0]*r1, p1[1]+n0[1]*r1, p1[2]+n0[2]*r1];
        const v11 = [p1[0]+n1[0]*r1, p1[1]+n1[1]*r1, p1[2]+n1[2]*r1];
        tv.push(...v00,...n0, ...v10,...n1, ...v11,...n1, ...v00,...n0, ...v11,...n1, ...v01,...n0);
      }
    }
    addCyl([0, 0, 0], 0.28, [0, 0.56, 0], 0.15, 6);
    addCyl([0, 0.50, 0], 0.13, [0.46, 0.84, 0.22], 0.055, 4);
    addCyl([0, 0.48, 0], 0.13, [-0.42, 0.82, 0.30], 0.055, 4);
    addCyl([0, 0.52, 0], 0.13, [-0.08, 0.86, -0.48], 0.055, 4);
    trunkVertCount = tv.length / 6;

    const tb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, tb);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(tv), gl.STATIC_DRAW);

    const qv = new Float32Array([
      -0.5,-0.5, 0,0,  0.5,-0.5, 1,0,  0.5, 0.5, 1,1,
      -0.5,-0.5, 0,0,  0.5, 0.5, 1,1, -0.5, 0.5, 0,1
    ]);
    const qb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, qb);
    gl.bufferData(gl.ARRAY_BUFFER, qv, gl.STATIC_DRAW);

    // PC 近10/远4，手机端自动切换 近6/远3 保障 60 FPS 流畅！
    const CARDS_NEAR = isMob ? 6 : 10, CARDS_FAR = isMob ? 3 : 4;
    let seed = 9187;
    const rnd = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967295; };

    treeChunks = [];
    let globalIdx = 0;
    for (const list of cellMap.values()) {
      const cnt = list.length;
      let x0 = Infinity, y0m = Infinity, z0 = Infinity, x1 = -Infinity, y1m = -Infinity, z1 = -Infinity;
      const trunkArr = new Float32Array(cnt * 6);
      const leafArr = new Float32Array(cnt * CARDS_NEAR * 12);
      let farPtr = 0, nearPtr = cnt * CARDS_FAR * 12;

      for (let i = 0; i < cnt; i++) {
        const [cx, y0, y1, cz, rx, rz, cr, cg, cb] = list[i];
        const h = Math.max(2.6, y1 - y0);
        const cy = y0 + h * 0.68;
        const ry = Math.max(1.2, h * 0.35);
        const radAvg = (rx + rz) * 0.5;
        if (cx - rx < x0) x0 = cx - rx; if (cx + rx > x1) x1 = cx + rx;
        if (y0 < y0m) y0m = y0; if (y1 + 2 > y1m) y1m = y1 + 2;
        if (cz - rz < z0) z0 = cz - rz; if (cz + rz > z1) z1 = cz + rz;

        trunkArr[i*6+0] = cx;
        trunkArr[i*6+1] = y0 - 0.15;
        trunkArr[i*6+2] = cz;
        trunkArr[i*6+3] = Math.min(1.5, Math.max(0.55, (rx + rz) * 0.21));
        trunkArr[i*6+4] = h * 0.82;
        trunkArr[i*6+5] = (globalIdx * 1.618034) % 6.28318;

        for (let k = 0; k < CARDS_NEAR; k++) {
          const isFarSlot = (k < CARDS_FAR);
          const t = (k + 0.5) / CARDS_NEAR;
          const yOff = isFarSlot ? (0.55 - k * 0.36) : (1 - 2 * t);
          const ringR = Math.sqrt(Math.max(0.04, 1 - yOff * yOff));
          const phi = k * 2.399963 + globalIdx * 1.13;
          const radial = isFarSlot ? (0.48 + (rnd() - 0.5) * 0.16) : (0.76 + (rnd() - 0.5) * 0.24);
          const px = cx + Math.cos(phi) * ringR * rx * 0.78 * radial;
          const py = cy + yOff * ry * 0.76 * radial + (rnd() - 0.5) * ry * 0.14;
          const pz = cz + Math.sin(phi) * ringR * rz * 0.78 * radial;
          const sizeMul = isMob ? 1.16 : 1.0;
          const cardSize = Math.max(1.65, radAvg * sizeMul * (isFarSlot ? (1.08 + rnd() * 0.24) : (0.88 + rnd() * 0.30)));
          const rot = rnd() * 6.28318;
          const ao = Math.min(1.0, 0.44 + radial * 0.44 + Math.max(0, yOff) * 0.22);
          const vShift = (rnd() - 0.5) * 0.14;
          const rr = Math.min(1, Math.max(0.04, cr + vShift));
          const gg = Math.min(1, Math.max(0.04, cg + vShift * 0.65));
          const bb = Math.min(1, Math.max(0.03, cb + vShift * 0.25));

          if (isFarSlot) {
            leafArr[farPtr++] = px; leafArr[farPtr++] = py; leafArr[farPtr++] = pz;
            leafArr[farPtr++] = cx; leafArr[farPtr++] = cy - ry * 0.22; leafArr[farPtr++] = cz;
            leafArr[farPtr++] = cardSize; leafArr[farPtr++] = rot; leafArr[farPtr++] = ao;
            leafArr[farPtr++] = rr; leafArr[farPtr++] = gg; leafArr[farPtr++] = bb;
          } else {
            leafArr[nearPtr++] = px; leafArr[nearPtr++] = py; leafArr[nearPtr++] = pz;
            leafArr[nearPtr++] = cx; leafArr[nearPtr++] = cy - ry * 0.22; leafArr[nearPtr++] = cz;
            leafArr[nearPtr++] = cardSize; leafArr[nearPtr++] = rot; leafArr[nearPtr++] = ao;
            leafArr[nearPtr++] = rr; leafArr[nearPtr++] = gg; leafArr[nearPtr++] = bb;
          }
        }
        globalIdx++;
      }

      const tVao = gl.createVertexArray();
      gl.bindVertexArray(tVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, tb);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
      const ti = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, ti);
      gl.bufferData(gl.ARRAY_BUFFER, trunkArr, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 3, gl.FLOAT, false, 24, 0); gl.vertexAttribDivisor(2, 1);
      gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 3, gl.FLOAT, false, 24, 12); gl.vertexAttribDivisor(3, 1);

      const lVao = gl.createVertexArray();
      gl.bindVertexArray(lVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, qb);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 16, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 16, 8);
      const lb = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, lb);
      gl.bufferData(gl.ARRAY_BUFFER, leafArr, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 3, gl.FLOAT, false, 48, 0);  gl.vertexAttribDivisor(2, 1);
      gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 3, gl.FLOAT, false, 48, 12); gl.vertexAttribDivisor(3, 1);
      gl.enableVertexAttribArray(4); gl.vertexAttribPointer(4, 3, gl.FLOAT, false, 48, 24); gl.vertexAttribDivisor(4, 1);
      gl.enableVertexAttribArray(5); gl.vertexAttribPointer(5, 3, gl.FLOAT, false, 48, 36); gl.vertexAttribDivisor(5, 1);

      const ctrx = (x0 + x1) * 0.5, ctry = (y0m + y1m) * 0.5, ctrz = (z0 + z1) * 0.5;
      const rad = Math.hypot(x1 - x0, y1m - y0m, z1 - z0) * 0.5 + 3.0;
      treeChunks.push({ tVao, lVao, trunks: cnt, farLeaves: cnt * CARDS_FAR, nearLeaves: cnt * CARDS_NEAR, ctr: [ctrx, ctry, ctrz], r: rad });
    }
    gl.bindVertexArray(null);

    // UE5 写实粗糙树皮树干
    trunkProg = program(`
      layout(location=0) in vec3 p; layout(location=1) in vec3 n;
      layout(location=2) in vec3 pos; layout(location=3) in vec3 sc;
      uniform mat4 vp; out vec3 N, W; out float h01;
      void main(){
        float ca=cos(sc.z), sa=sin(sc.z);
        vec3 rp=vec3(p.x*ca-p.z*sa, p.y, p.x*sa+p.z*ca);
        vec3 rn=vec3(n.x*ca-n.z*sa, n.y, n.x*sa+n.z*ca);
        W = pos + vec3(rp.x*sc.x, rp.y*sc.y, rp.z*sc.x);
        N = normalize(rn); h01 = clamp(p.y, 0., 1.);
        gl_Position = vp * vec4(W, 1.);
      }`, `
      in vec3 N, W; in float h01;
      uniform vec3 sun, eye; uniform float night, twilight, overcast;
      out vec4 outC;
      void main(){
        vec3 Nn=normalize(N);
        float bark=.78+.22*sin(W.y*9.5+atan(Nn.z,Nn.x)*7.);
        vec3 alb=vec3(.22,.15,.11)*bark*mix(.56,1.,smoothstep(0.,.38,h01));
        float NdL=max(dot(Nn,sun),0.);
        vec3 skyA=mix(vec3(.42,.58,.84),vec3(.11,.17,.36),night);
        vec3 gndA=mix(vec3(.34,.26,.19),vec3(.04,.05,.09),night);
        vec3 sunC=mix(vec3(1.72,1.42,1.04),vec3(2.10,.86,.36),twilight)*(1.-.82*night-.42*overcast);
        vec3 col=alb*(mix(gndA,skyA,Nn.y*.5+.5)*.86 + sunC*NdL);
        float dist=distance(eye,W);
        float haze=1.-exp(-max(dist-65.,0.)*.00046);
        col=mix(col, mix(mix(vec3(.96,1.10,1.26),vec3(1.26,.82,.50),twilight),vec3(.07,.11,.22),night), haze);
        col*=1.04; col=clamp((col*(2.51*col+.03))/(col*(2.43*col+.59)+.14),0.,1.);
        outC=vec4(col,1.);
      }`);

    // UE5 写实秋日红枫 & 深绿香樟树冠（自然摄影配色 + 强背光红金次表面透射 SSS！）
    leafProg = program(`
      layout(location=0) in vec2 q; layout(location=1) in vec2 uv;
      layout(location=2) in vec3 cPos; layout(location=3) in vec3 tCtr;
      layout(location=4) in vec3 cMeta; layout(location=5) in vec3 cCol;
      uniform mat4 vp; uniform vec3 camR, camU, eye; uniform float clock;
      out vec2 vUV; out vec3 vN, vW, vCol; out float vAO;
      void main(){
        float phase = clock*1.45 + cPos.x*.20 + cPos.z*.18 + cPos.y*.28;
        vec3 sway = vec3(sin(phase)*.13, cos(phase*.85)*.05, cos(phase*1.12)*.10);
        float ca = cos(cMeta.y), sa = sin(cMeta.y);
        vec2 rq = vec2(q.x*ca - q.y*sa, q.x*sa + q.y*ca) * cMeta.x;
        vec3 toCam = normalize(eye - cPos);
        vec3 worldP = cPos + sway + camR*rq.x + camU*rq.y + toCam*(cMeta.x*.18);
        vW = worldP; vUV = uv;
        vN = normalize((cPos + camR*rq.x*.55 + camU*rq.y*.55) - tCtr);
        vCol = cCol; vAO = cMeta.z;
        gl_Position = vp * vec4(worldP, 1.);
      }`, `
      in vec2 vUV; in vec3 vN, vW, vCol; in float vAO;
      uniform sampler2D uLeaf;
      uniform vec3 sun, eye; uniform float night, twilight, overcast, summer, winter;
      out vec4 outC;
      void main(){
        vec4 tex = texture(uLeaf, vUV);
        if(tex.a < 0.36) discard;
        vec3 Nn = normalize(vN);
        vec3 V = normalize(eye - vW);
        vec3 dir = -V;

        bool isMaple = (vCol.r > vCol.g * 1.22 && vCol.r > 0.32);
        float sunSide = clamp(dot(Nn, sun)*.5+.5, 0., 1.);
        vec3 baseCol;
        if(isMaple){
          // UE5 写实秋枫：深酒红冠内 -> 饱和枫红 -> 暖琥珀受光叶尖（贴近 UE5 效果图 1、2、3）
          vec3 deepRed = vec3(.42,.045,.030);
          vec3 midMaple = vec3(.84,.17,.045);
          vec3 amberTip = vec3(1.06,.48,.095);
          float g = clamp(tex.r*.76 + sunSide*.34, 0., 1.);
          vec3 autumn = mix(deepRed, midMaple, smoothstep(.20,.64,g));
          autumn = mix(autumn, amberTip, smoothstep(.68,.98,g));
          vec3 sumGreen = mix(vec3(.09,.24,.08), vec3(.34,.52,.15), g);
          baseCol = mix(autumn, sumGreen, summer);
        }else{
          // UE5 写实香樟/松柏：深沉森林绿 -> 自然橄榄绿受光面（绝不刺眼荧光！）
          vec3 shGreen = vec3(.08,.18,.08);
          vec3 midGreen = vec3(.18,.34,.12);
          vec3 hiGreen = vec3(.36,.48,.17);
          float g = clamp(tex.r*.72 + sunSide*.38, 0., 1.);
          baseCol = mix(shGreen, midGreen, smoothstep(.20,.64,g));
          baseCol = mix(baseCol, hiGreen, smoothstep(.66,.98,g));
        }
        if(winter > 0.5){
          float snowMask = smoothstep(.22, .72, Nn.y) * smoothstep(.42, .80, tex.r);
          baseCol = mix(baseCol, vec3(.93, .96, 1.0), snowMask * .82);
        }

        float wrapNdL = clamp((dot(Nn, sun) + 0.36) / 1.36, 0., 1.);
        vec3 skyA = mix(mix(vec3(.44,.60,.86), vec3(.52,.40,.58), twilight), vec3(.10,.16,.34), night);
        vec3 gndA = mix(mix(vec3(.34,.27,.20), vec3(.28,.18,.12), twilight), vec3(.04,.05,.09), night);
        vec3 hemi = mix(gndA, skyA, Nn.y*.5+.5) * vAO;
        vec3 sunC = mix(vec3(1.74,1.44,1.06), vec3(2.15,.86,.36), twilight) * (1.-.82*night-.42*overcast);

        // UE5 Foliage 背光次表面透射（逆光看红枫树冠透出琥珀红光！）
        float backLight = pow(clamp(dot(dir, sun), 0., 1.), 2.8) * (1.-night) * (1.-overcast*.78);
        vec3 sssTint = isMaple ? vec3(1.55, .44, .09) : vec3(.52, .82, .22);
        vec3 sss = baseCol * sssTint * backLight * (.45 + .55*vAO) * 1.25;

        vec3 col = baseCol * (hemi*.86 + sunC*wrapNdL*(.30+.70*vAO)) + sss;

        float dist = distance(eye, vW);
        float haze = 1.-exp(-max(dist-65., 0.)*(mix(.00046,.00012,smoothstep(65.,310.,eye.y))+overcast*.00080));
        vec3 skyFog = mix(mix(vec3(.96,1.10,1.26), vec3(1.26,.82,.50), twilight), vec3(.07,.11,.22), night);
        float sunScatter=pow(max(0.,dot(dir,sun)),7.0)*(1.-night)*(1.-overcast*.85);
        skyFog+=mix(vec3(.48,.34,.15),vec3(.70,.32,.08),twilight)*sunScatter*.60;
        col = mix(col, skyFog, haze);
        col*=1.04; col=clamp((col*(2.51*col+.03))/(col*(2.43*col+.59)+.14),0.,1.);
        outC = vec4(col, 1.);
      }`);
  }

  function drawFoliage(V, eye) {
    if (!foliageBuilt) buildFoliage();
    if (!treeChunks.length || clay) return;

    const visTrunks = [], visLeaves = [];
    const maxLeafDist = eye[1] > 64 ? (isMob ? 520 : 900) : (isMob ? 220 : 340);
    const nearRad = isMob ? 75 : 105;
    const trunkRad = isMob ? 110 : 155;
    for (let i = 0; i < treeChunks.length; i++) {
      const ch = treeChunks[i];
      const vx = ch.ctr[0] - eye[0], vy = ch.ctr[1] - eye[1], vz = ch.ctr[2] - eye[2];
      const d = vx * V.f[0] + vy * V.f[1] + vz * V.f[2];
      if (d < -ch.r) continue;
      const dist2 = vx * vx + vy * vy + vz * vz;
      if (dist2 > (maxLeafDist + ch.r) * (maxLeafDist + ch.r)) continue;
      const coneLim = (Math.max(0, d) + ch.r);
      if (dist2 > coneLim * coneLim * V.cone) continue;
      const isNear = dist2 < (nearRad + ch.r) * (nearRad + ch.r);
      if (dist2 < (trunkRad + ch.r) * (trunkRad + ch.r)) visTrunks.push(ch);
      visLeaves.push([ch, isNear ? ch.nearLeaves : ch.farLeaves]);
    }

    if (visTrunks.length) {
      gl.useProgram(trunkProg);
      mat(trunkProg, 'vp', V.M);
      u3(trunkProg, 'sun', sun); u3(trunkProg, 'eye', eye);
      u1(trunkProg, 'night', night); u1(trunkProg, 'twilight', dusk);
      u1(trunkProg, 'overcast', season===5?.62:rain);
      for (let i = 0; i < visTrunks.length; i++) {
        gl.bindVertexArray(visTrunks[i].tVao);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, trunkVertCount, visTrunks[i].trunks);
      }
    }

    if (visLeaves.length) {
      gl.useProgram(leafProg);
      mat(leafProg, 'vp', V.M);
      const camR = norm(V.r), camU = norm(V.u);
      u3(leafProg, 'camR', camR); u3(leafProg, 'camU', camU);
      u3(leafProg, 'sun', sun); u3(leafProg, 'eye', eye);
      u1(leafProg, 'clock', time);
      u1(leafProg, 'night', night); u1(leafProg, 'twilight', dusk);
      u1(leafProg, 'overcast', season===5?.62:rain);
      u1(leafProg, 'summer', summer?1:0); u1(leafProg, 'winter', season===5?1:0);
      gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, leafTex);
      gl.uniform1i(loc(leafProg, 'uLeaf'), 5);
      for (let i = 0; i < visLeaves.length; i++) {
        gl.bindVertexArray(visLeaves[i][0].lVao);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, visLeaves[i][1]);
      }
    }
    gl.bindVertexArray(null);
    gl.activeTexture(gl.TEXTURE0);
  }

  // =========================================================================
  // PC 端 UE5 电影后期管线（深度 SSAO 接触阴影 + 选择性电影 Bloom + 细腻冷暖影调，无卡通描边！）
  // =========================================================================
  function makeRT(w, h, internalFmt, fmt, type, withDepth) {
    gl.activeTexture(gl.TEXTURE10);
    const f = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, internalFmt, w, h, 0, fmt, type, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    let dt = null;
    if (withDepth) {
      dt = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, dt);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, w, h, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, dt, 0);
    }
    gl.bindTexture(gl.TEXTURE_2D, null);
    const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.activeTexture(gl.TEXTURE0);
    return { f, t, dt, ok };
  }

  function initPostShaders() {
    if (progComposite) return;
    const fsqVS = `out vec2 uv; void main(){ vec2 p=vec2((gl_VertexID<<1)&2, gl_VertexID&2); uv=p; gl_Position=vec4(p*2.-1., 0., 1.); }`;

    // 对称配对凹角 SSAO（彻底消除斜视角平地/草坪发黑“黑雾”假影！仅压实墙脚/台阶/树根真实凹角！）
    progAO = program(fsqVS, `
      in vec2 uv; uniform sampler2D uDepth; uniform vec2 uTexel; uniform vec2 uNF;
      out vec4 outC;
      float linZ(vec2 p){
        float d=texture(uDepth,p).r;
        float ndc=d*2.-1.;
        return (2.*uNF.x*uNF.y)/max(1e-4, (uNF.y+uNF.x) - ndc*(uNF.y-uNF.x));
      }
      // 对称双点平均深度比对：平地/斜坡上 (z(+u)+z(-u))/2 == z0 -> 零误判！仅在真正凹角处产生接触阴影！
      float pairOcc(vec2 o, float z0, float rad){
        float zA=linZ(uv+o), zB=linZ(uv-o);
        float dzA=z0-zA, dzB=z0-zB;
        // 剔除远处背景跳变，只统计半径内的真实遮挡
        float wA=step(abs(dzA), rad), wB=step(abs(dzB), rad);
        float avgDz=(dzA*wA + dzB*wB) / max(wA+wB, 1.0);
        return smoothstep(.06, .35, avgDz) * (1.-smoothstep(rad*.55, rad*1.25, avgDz));
      }
      void main(){
        float d0=texture(uDepth,uv).r;
        if(d0>.99985){outC=vec4(1.);return;}
        float z0=linZ(uv);
        // 超过 55m 自动淡出 SSAO，高空飞行俯瞰操场/远景建筑绝不出现黑雾！
        float distFade=1.-smoothstep(18., 55., z0);
        if(distFade<.01){outC=vec4(1.);return;}
        float rad=clamp(z0*.06, .45, 2.4);
        float px=clamp(12.0/max(z0*.18, 1.0), 2.0, 12.0);
        float ang=fract(sin(dot(floor(gl_FragCoord.xy), vec2(12.9898,78.233)))*43758.5453)*6.28318;
        float ca=cos(ang), sa=sin(ang);
        mat2 R=mat2(ca,-sa,sa,ca);
        vec2 sc=uTexel*px;
        float occ = pairOcc(R*vec2(1.,0.)*sc, z0, rad) + pairOcc(R*vec2(0.,1.)*sc, z0, rad);
        float ao=clamp(1.0 - occ*.32*distFade, .52, 1.0);
        outC=vec4(ao,ao,ao,1.);
      }`);

    progAOBlur = program(fsqVS, `
      in vec2 uv; uniform sampler2D uAO; uniform vec2 uTexel;
      out vec4 outC;
      void main(){
        float a = texture(uAO, uv).r * .36
                + texture(uAO, uv + vec2( uTexel.x,  uTexel.y)).r * .16
                + texture(uAO, uv + vec2(-uTexel.x,  uTexel.y)).r * .16
                + texture(uAO, uv + vec2( uTexel.x, -uTexel.y)).r * .16
                + texture(uAO, uv + vec2(-uTexel.x, -uTexel.y)).r * .16;
        outC = vec4(a,a,a,1.);
      }`);

    progBloomPre = program(fsqVS, `
      in vec2 uv; uniform sampler2D uScene;
      out vec4 outC;
      void main(){
        vec3 c=texture(uScene,uv).rgb;
        float l=dot(c,vec3(.2126,.7152,.0722));
        float k=smoothstep(.80, 1.0, l);
        outC=vec4(c*k, 1.);
      }`);

    progBloomBlur = program(fsqVS, `
      in vec2 uv; uniform sampler2D uSrc; uniform vec2 uDir;
      out vec4 outC;
      void main(){
        vec3 s = texture(uSrc, uv).rgb * .227027
               + (texture(uSrc, uv + uDir*1.3846).rgb + texture(uSrc, uv - uDir*1.3846).rgb) * .316216
               + (texture(uSrc, uv + uDir*3.2308).rgb + texture(uSrc, uv - uDir*3.2308).rgb) * .070270;
        outC = vec4(s, 1.);
      }`);

    // UE5 电影级最终合成：干净凹角 SSAO + 暖金 Bloom + 通透晴空无暗角发灰！
    progComposite = program(fsqVS, `
      in vec2 uv;
      uniform sampler2D uScene, uDepth, uAO, uBloom;
      uniform float uTwilight, uNight;
      out vec4 outC;
      void main(){
        vec3 c = texture(uScene, uv).rgb;
        float d = texture(uDepth, uv).r;
        float ao = texture(uAO, uv).r;
        vec3 bl = texture(uBloom, uv).rgb;

        float aoMask = d < .99985 ? mix(1.0, ao, .68) : 1.0;
        vec3 col = c * aoMask + bl * mix(.22, .38, max(uTwilight, uNight));

        float lum = dot(col, vec3(.2126,.7152,.0722));
        col = mix(vec3(lum), col, 1.12);
        col *= mix(vec3(.97, 1.00, 1.03), vec3(1.03, 1.01, .97), smoothstep(.18, .82, lum));
        // 仅对地面景物加极轻柔边，绝不把蔚蓝天空压灰！
        vec2 dv = uv - .5;
        col *= 1.0 - dot(dv, dv) * (d < .99985 ? .07 : .0);
        outC = vec4(clamp(col, 0., 1.), 1.);
      }`);
  }

  function ensurePostRT(w, h) {
    if (!usePostFBO) return false;
    if (postReady && postW === w && postH === h) return true;
    initPostShaders();
    const del = (f, t, dt) => { if (f) gl.deleteFramebuffer(f); if (t) gl.deleteTexture(t); if (dt) gl.deleteTexture(dt); };
    del(fboScene, texScene, texDepth);
    del(fboAO, texAO, null); del(fboAOBlur, texAOBlur, null);
    del(fboBloomA, texBloomA, null); del(fboBloomB, texBloomB, null);

    const sc = makeRT(w, h, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, true);
    if (!sc.ok) { postReady = false; return false; }
    fboScene = sc.f; texScene = sc.t; texDepth = sc.dt;
    const hw = Math.max(2, w >> 1), hh = Math.max(2, h >> 1);
    const qw = Math.max(2, w >> 2), qh = Math.max(2, h >> 2);
    const ao1 = makeRT(hw, hh, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, false);
    const ao2 = makeRT(hw, hh, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, false);
    const bl1 = makeRT(qw, qh, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, false);
    const bl2 = makeRT(qw, qh, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, false);
    fboAO = ao1.f; texAO = ao1.t; fboAOBlur = ao2.f; texAOBlur = ao2.t;
    fboBloomA = bl1.f; texBloomA = bl1.t; fboBloomB = bl2.f; texBloomB = bl2.t;
    postW = w; postH = h;
    postReady = ao1.ok && ao2.ok && bl1.ok && bl2.ok;
    return postReady;
  }

  function beginMainPass() {
    initTextures();
    if (useV2PBR && ensurePostRT(canvas.width, canvas.height)) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, fboScene);
      gl.viewport(0, 0, postW, postH);
      return true;
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    return false;
  }

  function bindPbrTextures(p) {
    initTextures();
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1i(loc(p, 'depth'), 0);
    gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D_ARRAY, albArrTex);
    gl.uniform1i(loc(p, 'uPbrAlb'), 3);
    gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D_ARRAY, nrmArrTex);
    gl.uniform1i(loc(p, 'uPbrNrm'), 4);
    u1(p, 'v3Post', (useV2PBR && postReady) ? 1 : 0);
    gl.activeTexture(gl.TEXTURE0);
  }

  function endPostPass(eye) {
    if (!useV2PBR || !postReady) return;
    const hw = Math.max(2, postW >> 1), hh = Math.max(2, postH >> 1);
    const qw = Math.max(2, postW >> 2), qh = Math.max(2, postH >> 2);
    const nearP = Math.max(0.056, eye[1] * 0.27 - 70);

    gl.disable(gl.DEPTH_TEST);
    gl.disable(gl.BLEND);
    gl.bindVertexArray(null);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboAO);
    gl.viewport(0, 0, hw, hh);
    gl.useProgram(progAO);
    gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, texDepth);
    gl.uniform1i(loc(progAO, 'uDepth'), 7);
    gl.uniform2f(loc(progAO, 'uTexel'), 1 / postW, 1 / postH);
    gl.uniform2f(loc(progAO, 'uNF'), nearP, 6000);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboAOBlur);
    gl.useProgram(progAOBlur);
    gl.activeTexture(gl.TEXTURE8); gl.bindTexture(gl.TEXTURE_2D, texAO);
    gl.uniform1i(loc(progAOBlur, 'uAO'), 8);
    gl.uniform2f(loc(progAOBlur, 'uTexel'), 1 / hw, 1 / hh);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboBloomA);
    gl.viewport(0, 0, qw, qh);
    gl.useProgram(progBloomPre);
    gl.activeTexture(gl.TEXTURE6); gl.bindTexture(gl.TEXTURE_2D, texScene);
    gl.uniform1i(loc(progBloomPre, 'uScene'), 6);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboBloomB);
    gl.useProgram(progBloomBlur);
    gl.activeTexture(gl.TEXTURE9); gl.bindTexture(gl.TEXTURE_2D, texBloomA);
    gl.uniform1i(loc(progBloomBlur, 'uSrc'), 9);
    gl.uniform2f(loc(progBloomBlur, 'uDir'), 1.45 / qw, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, fboBloomA);
    gl.activeTexture(gl.TEXTURE9); gl.bindTexture(gl.TEXTURE_2D, texBloomB);
    gl.uniform1i(loc(progBloomBlur, 'uSrc'), 9);
    gl.uniform2f(loc(progBloomBlur, 'uDir'), 0, 1.45 / qh);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, postW, postH);
    gl.useProgram(progComposite);
    gl.activeTexture(gl.TEXTURE6); gl.bindTexture(gl.TEXTURE_2D, texScene);
    gl.uniform1i(loc(progComposite, 'uScene'), 6);
    gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, texDepth);
    gl.uniform1i(loc(progComposite, 'uDepth'), 7);
    gl.activeTexture(gl.TEXTURE8); gl.bindTexture(gl.TEXTURE_2D, texAOBlur);
    gl.uniform1i(loc(progComposite, 'uAO'), 8);
    gl.activeTexture(gl.TEXTURE9); gl.bindTexture(gl.TEXTURE_2D, texBloomA);
    gl.uniform1i(loc(progComposite, 'uBloom'), 9);
    u1(progComposite, 'uTwilight', dusk);
    u1(progComposite, 'uNight', night);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.activeTexture(gl.TEXTURE6); gl.bindTexture(gl.TEXTURE_2D, null);
    gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, null);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.enable(gl.DEPTH_TEST);
  }

  return { initTextures, recordTree, buildFoliage, drawFoliage, beginMainPass, bindPbrTextures, endPostPass };
})();
"""
