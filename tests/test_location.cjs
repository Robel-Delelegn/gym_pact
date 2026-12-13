const assert=require('node:assert/strict');
const {current}=require('../public/location.js').GymPactLocation;
(async()=>{
 let requested=false;
 const result=current({geolocation:{getCurrentPosition(ok,fail,options){requested=true;assert.equal(options.enableHighAccuracy,true);ok({coords:{latitude:1,longitude:2,accuracy:5}})}}},true);
 assert.equal(requested,true,'Location request must begin synchronously on the user gesture');assert.deepEqual(await result,{lat:1,lon:2,accuracy:5});
 for(const code of [1,2,3])await assert.rejects(current({geolocation:{getCurrentPosition(ok,fail){fail({code})}}},true),e=>e.code===code&&!!e.locationTitle);
 await assert.rejects(current({},true),e=>e.code==='unsupported');await assert.rejects(current({},false),e=>e.code==='insecure');
 console.log('Location request and failure tests passed');
})();
