new Promise(resolve => {
  if (location.origin !== 'https://music.163.com' || typeof window.WM?.getToken !== 'function') {
    resolve('');
    return;
  }
  const timeout = setTimeout(() => resolve(''), 7500);
  try {
    window.WM.getToken('bd5d2f973ef74cd2a61325a412ae54d9', token => {
      clearTimeout(timeout);
      resolve(token || '');
    });
  } catch {
    clearTimeout(timeout);
    resolve('');
  }
})
