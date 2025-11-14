// Simple client-side timer and session-complete POST
let timerInterval = null;
let remaining = 0;
let running = false;


function startTimer(minutes){
remaining = minutes * 60;
if(timerInterval) clearInterval(timerInterval);
running = true;
updateDisplay();
timerInterval = setInterval(()=>{
if(remaining<=0){
clearInterval(timerInterval);
running = false;
sessionComplete(minutes);
return;
}
remaining -= 1;
updateDisplay();
}, 1000);
}


function pauseTimer(){
if(timerInterval) clearInterval(timerInterval);
running = false;
}


function updateDisplay(){
const el = document.getElementById('timer-display');
const m = Math.floor(remaining/60);
const s = remaining%60;
el.textContent = `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
}


function sessionComplete(minutes){
fetch('/session_complete', {
method: 'POST',
headers: {'Content-Type':'application/json'},
body: JSON.stringify({minutes: minutes})
}).then(r=>r.json()).then(data=>{
if(data.ok){
alert(`Session complete! You earned ${data.earned} points. Total: ${data.total_points}`);
window.location.reload();
} else {
alert('Error: '+(data.error||'unknown'));
}
});
}