/* Shared English-only label policy for the canvas compatibility renderer. */
(function(root){
 function englishProps(_zoom,feature){
  return ['name:en','name_en'].filter(key=>typeof feature.props[key]==='string'&&feature.props[key].trim()&&!/\p{Script=Arabic}/u.test(feature.props[key]));
 }
 function mapRules(P){
  const polygon=(dataLayer,fill,minzoom=0)=>({dataLayer,minzoom,symbolizer:new P.PolygonSymbolizer({fill})});
  const line=(dataLayer,color,width,minzoom=0)=>({dataLayer,minzoom,symbolizer:new P.LineSymbolizer({color,width})});
  const text=(dataLayer,minzoom,size)=>({dataLayer,minzoom,symbolizer:new P.CenteredTextSymbolizer({labelProps:englishProps,font:`600 ${size}px sans-serif`,fill:'#34445b',stroke:'#fff',width:2})});
  return {
   paintRules:[polygon('landcover','#e4eddd'),polygon('landuse','#eef0e7'),polygon('park','#d8e8cb'),polygon('water','#b6d9e6'),line('waterway','#a6cfdf',1),line('boundary','#b7b6c4',.7),polygon('building','#dededb',14),line('transportation','#d9d6cf',z=>z<12?1:5),line('transportation','#fff',z=>z<12?.6:3),line('aeroway','#cccfd6',2,11)],
   labelRules:[text('place',0,13),text('poi',15,11),text('transportation_name',14,10),text('water_name',5,11)]
  };
 }
 root.GymPactEnglishMap={englishProps,mapRules};
})(typeof module==='object'?module.exports:window);
