(() => {
  if (location.origin !== 'https://music.163.com' ||
      !document.body?.innerText.includes('扫码登录')) return null;
  const qr = [...document.querySelectorAll('canvas')].find(canvas => {
    const {width, height} = canvas.getBoundingClientRect();
    return width >= 100 && width <= 280 && width === height;
  });
  if (!qr) return null;
  const pixels = qr.getContext('2d').getImageData(0, 0, qr.width, qr.height).data;
  const hasDarkPixels = pixels.some((value, index) => index % 4 === 3 &&
    value > 0 && pixels[index - 3] + pixels[index - 2] + pixels[index - 1] < 384);
  return hasDarkPixels ? qr.toDataURL('image/png') : null;
})()
