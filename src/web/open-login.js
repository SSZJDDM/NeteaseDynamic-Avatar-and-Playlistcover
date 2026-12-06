(() => {
  if (location.origin !== 'https://music.163.com' ||
      document.readyState === 'loading' || !document.body ||
      document.body.innerText.includes('扫码登录')) return;
  const control = document.querySelector('a[data-action="login"]');
  if (control?.getClientRects().length) control.click();
})()
