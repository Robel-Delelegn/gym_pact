'use strict';
window.GymPactGoogleMap=(()=>{
 let loading;
 function load(key){
  if(window.google?.maps?.Map)return Promise.resolve();
  if(loading)return loading;
  loading=new Promise((resolve,reject)=>{
   const script=document.createElement('script');
   const timer=setTimeout(()=>reject(new Error('Google Maps timed out.')),20000);
   window.gymPactGoogleReady=()=>{clearTimeout(timer);resolve()};
   window.gm_authFailure=()=>{clearTimeout(timer);reject(new Error('Check the Google Maps key, website restrictions, and billing.'));document.querySelector('#map-error')?.replaceChildren(document.createTextNode('Google Maps could not be authorised. Check the configured browser key, billing and website restrictions.'))};
   script.nonce=document.querySelector('script[nonce]')?.nonce||'';
   script.src='https://maps.googleapis.com/maps/api/js?'+new URLSearchParams({key,loading:'async',callback:'gymPactGoogleReady',language:'en',v:'quarterly'});
   script.onerror=()=>{clearTimeout(timer);reject(new Error('Google Maps could not load.'))};
   document.head.append(script);
  }).catch(error=>{loading=null;throw error});return loading;
 }
 async function create(key,container,isCurrent){
  await load(key);if(!isCurrent())return null;
  const G=google.maps;
  const actual=new G.Map(container,{center:{lat:20,lng:0},zoom:2,minZoom:2,maxZoom:20,mapTypeControl:false,streetViewControl:false,fullscreenControl:false,renderingType:G.RenderingType.RASTER,gestureHandling:'greedy'});
  let area;const markers=[];
  const point=p=>({lat:p.lat(),lng:p.lng(),wrap(){return this}});
  const move=({center,zoom})=>{actual.setCenter({lat:center[1],lng:center[0]});actual.setZoom(zoom)};
  const setArea=data=>{const paths=data.geometry.coordinates[0].map(([lng,lat])=>({lat,lng}));if(area)area.setPaths(paths);else area=new G.Polygon({map:actual,paths,fillColor:'#ee633d',fillOpacity:.15,strokeColor:'#be4024',strokeWeight:2,clickable:false})};
  const map={getZoom:()=>actual.getZoom(),getCenter:()=>point(actual.getCenter()),jumpTo:move,easeTo:move,setStyle:()=>{},resize:()=>G.event.trigger(actual,'resize'),isStyleLoaded:()=>true,getSource:()=>area?{setData:setArea}:null,addSource:(_id,{data})=>setArea(data),addLayer:()=>{},remove:()=>{markers.forEach(m=>{G.event.clearInstanceListeners(m);m.setMap(null)});area?.setMap(null);G.event.clearInstanceListeners(actual);container.replaceChildren()}};
  // The standard marker works on raster maps without requiring a separate Google map ID.
  const library={Marker:class{
   constructor(){this.marker=new G.Marker({draggable:true,title:'Selected gym location — drag to adjust'});markers.push(this.marker)}
   setLngLat(p){this.marker.setPosition({lat:p.lat,lng:p.lng});return this}
   addTo(){this.marker.setMap(actual);return this}
   getElement(){return {setAttribute:(_name,value)=>this.marker.setTitle(value)}}
   getLngLat(){return point(this.marker.getPosition())}
   on(name,fn){this.marker.addListener(name,fn)}
  }};
  return {map,library,onClick:fn=>actual.addListener('click',event=>{if(event.latLng)fn(point(event.latLng))})};
 }
 return {create};
})();
