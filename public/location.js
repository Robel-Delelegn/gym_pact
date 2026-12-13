(function(root){
 function failure(code){
  const messages={
   1:['Location blocked by browser','The browser or device blocked location access. If no prompt appeared, open this site directly in Chrome or Safari and allow Location in site settings. Also check device Location Services.'],
   2:['Device location unavailable','Your device could not determine its position. Turn on Location Services and try again. If this is an embedded preview, try opening the site directly in Chrome or Safari.'],
   3:['Location request timed out','No position arrived in time. Check Location Services and your connection, then try again. This does not mean permission was denied.'],
   insecure:['Secure connection needed','Open GymPact over HTTPS to use location on your phone. Localhost works only on the device running the server.'],
   unsupported:['Location not supported','This browser does not provide location access. Open GymPact directly in Chrome or Safari.']
  };
  const [title,message]=messages[code]||messages[2];const error=new Error(message);error.locationTitle=title;error.code=code;return error;
 }
 function current(nav,secure,options={}){
  return new Promise((resolve,reject)=>{
   if(!secure)return reject(failure('insecure'));
   if(!nav.geolocation)return reject(failure('unsupported'));
   // Start immediately on the button gesture, before any asynchronous permission inspection.
   nav.geolocation.getCurrentPosition(p=>resolve({lat:p.coords.latitude,lon:p.coords.longitude,accuracy:p.coords.accuracy}),e=>reject(failure(e.code)),{enableHighAccuracy:true,timeout:20000,maximumAge:0,...options});
  });
 }
 root.GymPactLocation={current,failure};
})(typeof module==='object'?module.exports:window);
