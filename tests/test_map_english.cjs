const assert=require('node:assert/strict');
const {englishProps}=require('../public/map-english.js').GymPactEnglishMap;
assert.deepEqual(englishProps(15,{props:{name:'دبي','name:en':'Dubai'}}),['name:en']);
assert.deepEqual(englishProps(15,{props:{name:'دبي','name:latin':'Dubayy'}}),[]);
assert.deepEqual(englishProps(15,{props:{'name:en':'دبي',name_en:'Dubai'}}),['name_en']);
assert.deepEqual(englishProps(15,{props:{'name:en':'',name:'Dubai'}}),[]);
const style=require('../public/assets/map-en.json');
for(const layer of style.layers){const field=layer.layout?.['text-field'];if(field&&JSON.stringify(field).includes('name'))assert.deepEqual(field,['coalesce',['get','name:en'],['get','name_en'],'']);}
console.log('English-only map policy tests passed');
