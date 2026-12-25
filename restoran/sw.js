// Bildirimi gösterir, dokununca o sohbeti açar. Sayfayı önbelleğe almaz.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('push',e=>{const n=e.data.json().notification;
  e.waitUntil(self.registration.showNotification(n.title,{body:n.body,lang:n.lang,data:n.navigate}))});
self.addEventListener('notificationclick',e=>{const adres=e.notification.data;e.notification.close();
  e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(([acik])=>{
    if(!acik)return clients.openWindow(adres);
    acik.postMessage(adres);return acik.focus()}))});
