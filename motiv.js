/* Motiv webů Mamuta (koncerty i trička; v merch/template.html je kopie, měnit obojí):
   světlý ve dne, tmavý v noci (slunce nad/pod obzorem v Jihlavě). Telefon se zapnutým tmavým
   režimem systému: vždy tmavý. Ruční přepnutí (.motiv) platí do nejbližšího východu/západu slunce. */
(function(){
var R=Math.PI/180,LAT=49.40,LON=15.59,de=document.documentElement;
function vyska(t){var d=t/864e5-10957.5,g=(357.529+.98560028*d)*R,L=(280.459+.98564736*d+1.915*Math.sin(g)+.02*Math.sin(2*g))*R,
  e=(23.439-3.6e-7*d)*R,ra=Math.atan2(Math.cos(e)*Math.sin(L),Math.cos(L)),dec=Math.asin(Math.sin(e)*Math.sin(L)),
  ha=(280.46061837+360.98564736629*d+LON)*R-ra;
  return Math.asin(Math.sin(LAT*R)*Math.sin(dec)+Math.cos(LAT*R)*Math.cos(dec)*Math.cos(ha))/R}
function den(t){return vyska(t)>-0.833}
function zmena(t){var s=den(t);for(var i=1;i<=300;i++){var u=t+i*3e5;if(den(u)!==s)return u}return t+864e5}
var mob=matchMedia("(hover: none) and (pointer: coarse)"),tm=matchMedia("(prefers-color-scheme: dark)");
function auto(t){return (mob.matches&&tm.matches)||!den(t)?"dark":"light"}
function cti(k){try{return localStorage.getItem(k)}catch(e){return null}}
function pis(k,v){try{v===null?localStorage.removeItem(k):localStorage.setItem(k,v)}catch(e){}}
function nastav(){var t=Date.now(),m=cti("mamut-motiv");
  if(!(+cti("mamut-motiv-do")>t)){if(m){pis("mamut-motiv",null);pis("mamut-motiv-do",null)}m=null}
  var n=m||auto(t),b=de.dataset.theme;if(b!==n){de.dataset.theme=n;if(b)dispatchEvent(new Event("mamut-motiv"))}}
nastav();setInterval(nastav,6e4);
document.addEventListener("visibilitychange",function(){if(!document.hidden)nastav()});
if(tm.addEventListener)tm.addEventListener("change",nastav);
document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest(".motiv");if(!b)return;
  var t=Date.now(),nov=de.dataset.theme==="dark"?"light":"dark";
  if(nov===auto(t)){pis("mamut-motiv",null);pis("mamut-motiv-do",null)}else{pis("mamut-motiv",nov);pis("mamut-motiv-do",String(zmena(t)))}
  nastav()});
})();
