use anyhow::{Context, Result, bail};
use base64::{Engine, engine::general_purpose::STANDARD};
use image::{
    AnimationDecoder, Frame, Frames, ImageFormat, ImageReader, RgbaImage,
    codecs::{gif::GifDecoder, png::PngDecoder, webp::WebPDecoder},
    imageops::{self, FilterType},
};
use serde::Serialize;
use std::{
    fs::File,
    io::{Cursor, Read, Write},
    path::Path,
};
use webp_animation::{Encoder, EncoderOptions, EncodingConfig};

pub const UPLOAD_LIMIT: usize = 5 * 1024 * 1024;
const INPUT_LIMIT: u64 = 64 * 1024 * 1024;
const PREVIEW_LIMIT: usize = 8 * 1024 * 1024;

#[derive(Serialize)]
pub struct MediaInfo {
    name: String,
    width: u32,
    height: u32,
    format: &'static str,
    frames: usize,
    bytes: usize,
    preview: String,
    quality: Option<u8>,
}

impl MediaInfo {
    fn new(
        name: String,
        format: ImageFormat,
        size: (u32, u32),
        frames: usize,
        bytes: usize,
        preview: String,
    ) -> Self {
        let format = match format {
            ImageFormat::Gif => "GIF",
            ImageFormat::Png => "PNG",
            ImageFormat::Jpeg => "JPEG",
            _ => "WebP",
        };
        Self {
            name,
            width: size.0,
            height: size.1,
            format,
            frames,
            bytes,
            preview,
            quality: None,
        }
    }
}

pub struct Media {
    name: String,
    bytes: Vec<u8>,
    format: ImageFormat,
    converted: Option<(String, Vec<u8>)>,
}

struct Animation {
    size: (u32, u32),
    frames: Vec<(RgbaImage, u32)>,
}

impl Media {
    pub fn open(path: &Path) -> Result<(Self, MediaInfo)> {
        let file = File::open(path).context("无法打开所选文件")?;
        let mut bytes = Vec::new();
        file.take(INPUT_LIMIT + 1).read_to_end(&mut bytes)?;
        if bytes.len() as u64 > INPUT_LIMIT {
            bail!("图片超过 64 MiB，请缩小后重新导入");
        }
        let format = image::guess_format(&bytes).context("无法识别所选图片")?;
        let size = ImageReader::with_format(Cursor::new(&bytes), format).into_dimensions()?;
        if u64::from(size.0) * u64::from(size.1) > 40_000_000 {
            bail!("图片像素过多，请缩小后重新导入");
        }
        let animation = decode(&bytes, format, 240, false)?;
        let preview = preview(&bytes, format, &animation)?;
        let name = path
            .file_name()
            .context("文件名无效")?
            .to_string_lossy()
            .into_owned();
        let info = MediaInfo::new(
            name.clone(),
            format,
            size,
            animation.frames.len(),
            bytes.len(),
            preview,
        );
        Ok((
            Self {
                name,
                bytes,
                format,
                converted: None,
            },
            info,
        ))
    }

    pub fn convert(&mut self, size: u32, quality: u8, square: bool) -> Result<MediaInfo> {
        if size > 2048 || !(25..=100).contains(&quality) {
            bail!("转换尺寸或画质无效");
        }
        let animation = decode(&self.bytes, self.format, size, square)?;
        let mut quality = quality;
        let bytes = loop {
            let data = encode(&animation, quality)?;
            if data.len() <= UPLOAD_LIMIT || quality == 25 {
                break data;
            }
            quality = quality.saturating_sub(12).max(25);
        };
        let stem = Path::new(&self.name)
            .file_stem()
            .unwrap_or_default()
            .to_string_lossy();
        let (width, height) = animation.size;
        let name = format!("{stem}-{width}x{height}.webp");
        let frames = count_webp_frames(&bytes).max(1);
        let preview = if bytes.len() <= PREVIEW_LIMIT {
            data_url(ImageFormat::WebP, &bytes)
        } else {
            let animation = decode(&bytes, ImageFormat::WebP, 240, false)?;
            preview(&bytes, ImageFormat::WebP, &animation)?
        };
        let mut info = MediaInfo::new(
            name.clone(),
            ImageFormat::WebP,
            (width, height),
            frames,
            bytes.len(),
            preview,
        );
        info.quality = Some(quality);
        self.converted = Some((name, bytes));
        Ok(info)
    }

    pub fn webp(&self) -> Result<(&str, &[u8])> {
        if let Some((name, bytes)) = &self.converted {
            return Ok((name, bytes));
        }
        if self.format == ImageFormat::WebP {
            return Ok((&self.name, &self.bytes));
        }
        bail!("请先转换为 WebP");
    }
}

pub fn write_file(path: &Path, data: &[u8]) -> Result<()> {
    let directory = path.parent().context("无法定位保存目录")?;
    let mut file = tempfile::NamedTempFile::new_in(directory).context("无法在所选目录写入文件")?;
    file.write_all(data)?;
    file.persist(path).context("保存 WebP 失败")?;
    Ok(())
}

fn data_url(format: ImageFormat, bytes: &[u8]) -> String {
    format!(
        "data:{};base64,{}",
        format.to_mime_type(),
        STANDARD.encode(bytes)
    )
}

fn preview(bytes: &[u8], format: ImageFormat, animation: &Animation) -> Result<String> {
    if bytes.len() <= PREVIEW_LIMIT {
        return Ok(data_url(format, bytes));
    }
    Ok(data_url(ImageFormat::WebP, &encode(animation, 52)?))
}

fn decode(bytes: &[u8], format: ImageFormat, size: u32, square: bool) -> Result<Animation> {
    let input = Cursor::new(bytes);
    let mut frames: Frames<'_> = match format {
        ImageFormat::Gif => GifDecoder::new(input)?.into_frames(),
        ImageFormat::Png => {
            let decoder = PngDecoder::new(input)?;
            if !decoder.is_apng()? {
                return decode_static(bytes, format, size, square);
            }
            decoder.apng()?.into_frames()
        }
        ImageFormat::WebP => {
            let decoder = WebPDecoder::new(input)?;
            if !decoder.has_animation() {
                return decode_static(bytes, format, size, square);
            }
            decoder.into_frames()
        }
        ImageFormat::Jpeg => return decode_static(bytes, format, size, square),
        _ => bail!("请选择 GIF、WebP、PNG 或 JPEG 图片"),
    };
    let first = frames.next().transpose()?.context("图片没有可用帧")?;
    let output = dimensions(first.buffer().dimensions(), size, square);
    let mut animation = Animation {
        size: output,
        frames: Vec::new(),
    };
    let frame_bytes = u64::from(output.0) * u64::from(output.1) * 4;
    for frame in std::iter::once(Ok(first)).chain(frames) {
        let frame = frame?;
        if frame_bytes.saturating_mul(animation.frames.len() as u64 + 1) > 256 * 1024 * 1024 {
            bail!("动图帧尺寸或帧数过大，请选择更小的转换尺寸");
        }
        let delay = duration(&frame);
        let frame = resize(frame.into_buffer(), output, size != 0 && square);
        animation.frames.push((frame, delay));
    }
    Ok(animation)
}

fn decode_static(bytes: &[u8], format: ImageFormat, size: u32, square: bool) -> Result<Animation> {
    let frame = image::load_from_memory_with_format(bytes, format)?.into_rgba8();
    let output = dimensions(frame.dimensions(), size, square);
    let frame = resize(frame, output, size != 0 && square);
    Ok(Animation {
        size: output,
        frames: vec![(frame, 100)],
    })
}

fn duration(frame: &Frame) -> u32 {
    let (numerator, denominator) = frame.delay().numer_denom_ms();
    if numerator == 0 {
        return 100;
    }
    let duration = (f64::from(numerator) / f64::from(denominator)).round() as u32;
    duration.clamp(20, 0x00ff_ffff)
}

fn dimensions((width, height): (u32, u32), size: u32, square: bool) -> (u32, u32) {
    if size == 0 {
        return (width, height);
    }
    if square {
        return (size, size);
    }
    let longest = width.max(height);
    (
        (width * size / longest).max(1),
        (height * size / longest).max(1),
    )
}

fn resize(frame: RgbaImage, output: (u32, u32), square: bool) -> RgbaImage {
    if frame.dimensions() == output {
        return frame;
    }
    if !square {
        return imageops::resize(&frame, output.0, output.1, FilterType::Lanczos3);
    }
    let (width, height) = dimensions(frame.dimensions(), output.0, false);
    let resized = imageops::resize(&frame, width, height, FilterType::Lanczos3);
    let mut canvas = RgbaImage::new(output.0, output.1);
    imageops::replace(
        &mut canvas,
        &resized,
        i64::from((output.0 - width) / 2),
        i64::from((output.1 - height) / 2),
    );
    canvas
}

fn encode(animation: &Animation, quality: u8) -> Result<Vec<u8>> {
    let options = EncoderOptions {
        encoding_config: Some(EncodingConfig {
            method: 4,
            ..EncodingConfig::new_lossy(f32::from(quality))
        }),
        ..Default::default()
    };
    let mut encoder =
        Encoder::new_with_options(animation.size, options).context("无法初始化 WebP 编码器")?;
    let mut timestamp = 0i32;
    for (frame, delay) in &animation.frames {
        encoder
            .add_frame(frame.as_raw(), timestamp)
            .context("WebP 帧编码失败")?;
        timestamp = timestamp
            .checked_add(*delay as i32)
            .context("动图时长超出上限")?;
    }
    let mut data = encoder
        .finalize(timestamp)
        .context("生成 WebP 文件失败")?
        .to_vec();
    if animation
        .frames
        .iter()
        .any(|(frame, _)| frame.pixels().any(|pixel| pixel[3] < 255))
    {
        set_transparent_canvas(&mut data);
    }
    Ok(data)
}

fn set_transparent_canvas(data: &mut [u8]) {
    let Some(mut chunks) = data.get_mut(12..) else {
        return;
    };
    while chunks.len() >= 8 {
        let (header, payload) = chunks.split_at_mut(8);
        let size = u32::from_le_bytes(header[4..8].try_into().unwrap()) as usize;
        if payload.len() < size + size % 2 {
            return;
        }
        if header.starts_with(b"VP8X") && size == 10 && payload[0] & 0x02 != 0 {
            // The encoder can crop away transparent margins and omit the alpha flag.
            payload[0] |= 0x10;
        } else if header.starts_with(b"ANIM") && size == 6 {
            // The wrapper initializes the animation background to opaque white.
            payload[..4].fill(0);
            return;
        }
        chunks = &mut payload[size + size % 2..];
    }
}

pub fn count_webp_frames(bytes: &[u8]) -> usize {
    if !bytes.starts_with(b"RIFF") || bytes.get(8..12) != Some(b"WEBP") {
        return 0;
    }
    let mut chunks = &bytes[12..];
    let mut frames = 0;
    while let Some(header) = chunks.get(..8) {
        let size = u32::from_le_bytes(header[4..8].try_into().unwrap()) as usize;
        let Some(rest) = chunks.get(8 + size + size % 2..) else {
            return 0;
        };
        if header.starts_with(b"ANMF") {
            frames += 1
        }
        chunks = rest;
    }
    frames
}

#[cfg(test)]
mod tests {
    use super::*;
    use image::{Delay, Rgba, codecs::gif::GifEncoder};

    #[test]
    fn gif_preview_and_animated_webp_roundtrip() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let path = dir.path().join("animation.gif");
        let mut gif = GifEncoder::new(File::create(&path)?);
        let colors = [[230, 30, 10, 255], [10, 30, 230, 255], [20, 210, 40, 255]];
        let timings = [100, 170, 230];
        for (color, delay) in colors.into_iter().zip(timings) {
            let rgba = RgbaImage::from_pixel(48, 32, Rgba(color));
            gif.encode_frame(Frame::from_parts(
                rgba,
                0,
                0,
                Delay::from_numer_denom_ms(delay, 1),
            ))?;
        }
        drop(gif);
        let (mut image, imported) = Media::open(&path)?;
        assert_eq!(imported.frames, 3);
        assert!(imported.preview.starts_with("data:image/gif;base64,"));
        let info = image.convert(120, 78, true)?;
        assert_eq!((info.width, info.height, info.frames), (120, 120, 3));
        assert!(info.preview.starts_with("data:image/webp;base64,"));
        let (name, data) = image.webp()?;
        let result = decode(data, ImageFormat::WebP, 0, false)?;
        assert_eq!(
            result.frames.iter().map(|f| f.1).collect::<Vec<_>>(),
            timings
        );
        assert!(result.frames.iter().all(|f| f.0.get_pixel(0, 0)[3] == 0));
        let saved = dir.path().join(name);
        write_file(&saved, data)?;
        assert_eq!(std::fs::read(saved)?, data);
        Ok(())
    }
}
