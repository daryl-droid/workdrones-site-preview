(function(){
  var b=document.querySelector('.menu-btn'),n=document.getElementById('nav');
  if(b&&n){
    b.addEventListener('click',function(){var o=n.classList.toggle('open');b.setAttribute('aria-expanded',o?'true':'false');});
  }
  var y=document.getElementById('yr'); if(y){y.textContent=new Date().getFullYear();}

  // Demo / contact form: opens the visitor's email program with the details filled in.
  // Nothing is sent to a server or a third-party form service.
  var f=document.getElementById('demo-form');
  if(f){
    f.addEventListener('submit',function(e){
      e.preventDefault();
      if(!f.reportValidity()) return;
      var v=function(id){var el=document.getElementById(id);return el?el.value.trim():'';};
      var subject='Work Drones: '+v('interest')+(v('company')?' - '+v('company'):'');
      var body=[
        'Name: '+v('name'),
        'Company: '+v('company'),
        'Email: '+v('email'),
        'Phone: '+v('phone'),
        'Province / territory: '+v('region'),
        'I am interested in: '+v('interest'),
        '',
        'Tell us your vision:',
        v('message')
      ].join('\n');
      window.location.href='mailto:sales@westernworkdrones.ca?subject='+encodeURIComponent(subject)+'&body='+encodeURIComponent(body);
      var s=document.getElementById('form-status');
      if(s){s.hidden=false;}
    });
  }
})();
