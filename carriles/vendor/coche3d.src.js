/* Visor 3D del coche (GLB). Se compila con: esbuild src/coche3d.src.js --bundle --minify --format=iife --global-name=Coche3D --outfile=carriles/vendor/coche3d.js
   Dibuja el modelo con una cámara idéntica a la del canvas 2D (misma proyección), sobre un canvas transparente. */
import { WebGLRenderer, Scene, PerspectiveCamera, Matrix4, Box3, Vector3, Group, HemisphereLight, DirectionalLight, SRGBColorSpace, ACESFilmicToneMapping } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';

let dracoRuta='vendor/draco/';
export function ruta(r){ dracoRuta=r; }
let luzT=[], luzD=[], renderer=null, scene=null, cam=null, grupo=null, modelo=null, hemi=null, sol=null, largo=1, ok=false;
export function init(canvas){
  if(renderer) return true;
  try{ renderer=new WebGLRenderer({canvas,alpha:true,antialias:true,premultipliedAlpha:true,powerPreference:'high-performance'}); }catch(e){ renderer=null; return false; }
  renderer.outputColorSpace=SRGBColorSpace; renderer.toneMapping=ACESFilmicToneMapping; renderer.toneMappingExposure=1.05; renderer.setClearColor(0x000000,0);
  scene=new Scene(); cam=new PerspectiveCamera(); cam.matrixAutoUpdate=false; cam.matrixWorldAutoUpdate=false;
  hemi=new HemisphereLight(0xffffff,0x667080,1.6); scene.add(hemi); sol=new DirectionalLight(0xffffff,2.2); sol.position.set(-0.4,1,0.5); scene.add(sol);
  grupo=new Group(); grupo.matrixAutoUpdate=false; scene.add(grupo); return true;
}
export function listo(){ return ok; }
export function carga(buf){
  return new Promise((res,rej)=>{
    if(!renderer){ rej(new Error('sin WebGL')); return; }
    const L=new GLTFLoader(); const dr=new DRACOLoader(); dr.setDecoderPath(dracoRuta); L.setDRACOLoader(dr); L.setMeshoptDecoder(MeshoptDecoder);   /* admite GLB comprimidos con Draco o Meshopt */
    L.parse(buf,'',g=>{
      if(modelo){ grupo.remove(modelo); modelo.traverse(o=>{ if(o.geometry) o.geometry.dispose(); }); }
      const m=g.scene; const bb=new Box3().setFromObject(m,true), sz=bb.getSize(new Vector3()), c=bb.getCenter(new Vector3());
      const env=new Group(); env.add(m); m.position.set(-c.x,-bb.min.y,-c.z);   /* centrado en planta y apoyado en el suelo */
      let rot=0; if(sz.x>sz.z*1.15) rot=Math.PI/2;                          /* si el largo va en X, se gira para que el largo quede en Z */
      env.rotation.y=rot; env.updateMatrix(); largo=Math.max(sz.x,sz.z)||1;
      luzT=[]; luzD=[]; const vistos=new Set();                              /* luces del modelo, por nombre de material: pilotos traseros y faros */
      m.traverse(o=>{ if(!o.isMesh||!o.material||vistos.has(o.material)) return; vistos.add(o.material); const n=o.material.name||''; if(n==='Material.002'||n==='Material.007') luzT.push(o.material); else if(n==='LED_PHARE') luzD.push(o.material); });
      modelo=env; grupo.add(env); ok=true; res({largo,alto:sz.y,ancho:Math.min(sz.x,sz.z),bb:[bb.min.toArray(),bb.max.toArray()]});
    },err=>rej(err));
  });
}
export function quita(){ if(modelo&&grupo){ grupo.remove(modelo); } modelo=null; ok=false; if(renderer){ renderer.clear(); } }
/* p: {VW,VH,dpr,FP,CX,CY, m:[16] (modelo→cámara, columnas), esc: escala, dia:bool} */
export function dibuja(p){
  if(!renderer||!ok) return; const W=p.VW,H=p.VH;
  if(renderer.domElement.width!==W||renderer.domElement.height!==H){ renderer.setPixelRatio(1); renderer.setSize(W,H,false); }
  const n=0.5,f=2000, A=-(f+n)/(f-n), B=-2*f*n/(f-n);
  cam.projectionMatrix.set(2*p.FP/W,0,-(2*p.CX/W-1),0,  0,2*p.FP/H,-(1-2*p.CY/H),0,  0,0,A,B,  0,0,-1,0);
  cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
  grupo.matrix.fromArray(p.m); grupo.matrix.scale(new Vector3(p.esc/largo,p.esc/largo,p.esc/largo)); grupo.matrixWorld.copy(grupo.matrix); grupo.matrixWorldNeedsUpdate=false;
  grupo.children.forEach(c=>{ c.updateMatrixWorld(true); });
  for(const q of luzT){ q.emissive.setRGB(1,0,0); q.emissiveIntensity=p.freno?1.2:(p.dia?0:0.4); }     /* piloto trasero: freno = fuerte, noche = tenue */
  for(const q of luzD){ q.emissive.setRGB(1,0.93,0.78); q.emissiveIntensity=p.dia?0:1.8; }                  /* faros: encendidos de noche */
  hemi.intensity=p.dia?1.9:1.3; sol.intensity=p.dia?2.4:1.6; hemi.color.set(p.dia?0xffffff:0xaebbd6);
  renderer.render(scene,cam);
}
export function oculta(){ if(renderer) renderer.clear(); }
