(() => {
  if (location.origin !== 'https://music.163.com') return 801;
  const text = document.body?.innerText || '';
  if (/二维码(?:已)?(?:失效|过期)/.test(text)) return 800;
  if (/扫码进行二次验证|原设备扫码验证|设备扫码验证/.test(text)) return 804;
  if (/请在手机上确认|扫描成功|扫码成功/.test(text)) return 802;
  if (/数据加载失败，请关闭后重试/.test(text)) return 805;
  return 801;
})()
