(() => {
 const root=document.documentElement;
 let theme=localStorage.getItem('cc-theme') || (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');
 const btn=document.createElement('button'); btn.type='button'; btn.className='theme-switch';
 function paint(){ root.dataset.theme=theme; btn.textContent=theme==='dark'?'Light mode':'Dark mode'; btn.setAttribute('aria-pressed',String(theme==='dark')); }
 btn.addEventListener('click',()=>{theme=theme==='dark'?'light':'dark';localStorage.setItem('cc-theme',theme);paint();});
 document.querySelector('.bar').append(btn);paint();
})();
