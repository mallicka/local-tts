use crate::{
    models::{self, Config},
    Result, Studio,
};
use base64::{engine::general_purpose::STANDARD, Engine};
use rodio::{buffer::SamplesBuffer, OutputStream, Sink};
use serde_json::{json, Value};
use std::{
    io::{self, Cursor, Read},
    sync::{Arc, Mutex},
    thread,
    time::Duration,
};
use tauri::{AppHandle, Emitter, Manager};
use tokio::sync::mpsc;
use tokio_util::sync::CancellationToken;

#[derive(Default)]
pub struct Playback {
    cancel: CancellationToken,
    sink: Mutex<Option<Arc<Sink>>>,
}
#[tauri::command]
pub fn stop(app: AppHandle) {
    let state = app.state::<Studio>();
    if let Some(play) = state.play.lock().unwrap().take() {
        play.cancel.cancel();
        if let Some(sink) = play.sink.lock().unwrap().as_ref() {
            sink.stop()
        }
    }
    hide(&app);
}
fn hide(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("overlay") {
        let _ = w.hide();
    }
    let _ = app.emit("playback", Value::Null);
}
fn show(app: &AppHandle, name: &str, speed: f32) {
    if let Some(w) = app.get_webview_window("overlay") {
        if let Ok(Some(m)) = app
            .cursor_position()
            .and_then(|pos| app.monitor_from_point(pos.x, pos.y))
        {
            let size = m.size();
            let pos = m.position();
            let d = m.scale_factor();
            let _ = w.set_position(tauri::PhysicalPosition::new(
                pos.x + (size.width as i32 - (380. * d) as i32) / 2,
                pos.y + (56. * d) as i32,
            ));
        }
        let _ = w.show();
    }
    let _ = app.emit("playback", json!({"name":name,"speed":speed}));
}
#[tauri::command]
pub fn preview(app: AppHandle, text: String) {
    toggle(app, Some(text))
}
pub fn toggle(app: AppHandle, text: Option<String>) {
    let play = Arc::new(Playback::default());
    {
        let state = app.state::<Studio>();
        let mut current = state.play.lock().unwrap();
        if current.is_some() {
            drop(current);
            stop(app.clone());
            return;
        }
        *current = Some(play.clone());
    }
    tauri::async_runtime::spawn(async move {
        let result = tokio::select! {
        biased;
        _=play.cancel.cancelled()=>return,
        result=request(&app,text,play.clone())=>result
        };
        let state = app.state::<Studio>();
        let mut current = state.play.lock().unwrap();
        if current.as_ref().is_some_and(|p| Arc::ptr_eq(p, &play)) {
            current.take();
            drop(current);
            hide(&app);
            if let Err(e) = result {
                play.cancel.cancel();
                if let Some(sink) = play.sink.lock().unwrap().as_ref() {
                    sink.stop();
                }
                crate::report(&app, e)
            }
        }
    });
}
async fn request(app: &AppHandle, input: Option<String>, play: Arc<Playback>) -> Result<()> {
    let state = app.state::<Studio>();
    let cfg = state.config.lock().unwrap().clone();
    let local = cfg.mode == "local";
    let id = if local {
        models::local(app, "/health", None).await?["model_id"]
            .as_str()
            .ok_or("Load a local model or select a cloud API first")?
            .to_owned()
    } else {
        cfg.mode.clone()
    };
    let text = match input {
        Some(t) => t,
        None => {
            let handle = app.clone();
            let cancellation = play.cancel.clone();
            tokio::task::spawn_blocking(move || {
                crate::hotkey::wait_release()?;
                if cancellation.is_cancelled() {
                    return Err("Cancelled".into());
                }
                crate::clipboard::selection(&handle)
            })
            .await
            .map_err(|e| e.to_string())??
        }
    };
    if text.trim().is_empty() || text.chars().count() > 50000 {
        return Err("Select between 1 and 50,000 characters".into());
    }
    let name = if local {
        models::find(&id)?["name"].as_str().unwrap()
    } else {
        &cfg.providers
            .get(&id)
            .ok_or("Configure a provider first")?
            .model
    };
    if play.cancel.is_cancelled() {
        return Ok(());
    }
    show(app, name, cfg.speed);
    let req = if local {
        let conn = state.side.get()?;
        let m = models::find(&id)?;
        let reference = if m["clone"] == true && !cfg.reference.is_empty() {
            Some(&cfg.reference)
        } else {
            None
        };
        state.client.post(format!("{}/v1/audio/speech",conn.url)).bearer_auth(conn.token).json(&json!({"model":id,"input":text,"voice":cfg.voices.get(&id).map(String::as_str).unwrap_or("default"),"speed":cfg.speed,"response_format":"wav","reference":reference}))
    } else {
        cloud(&state.cloud, &cfg, &text)?
    };
    let mut res = req.send().await.map_err(|e| e.without_url().to_string())?;
    if !res.status().is_success() {
        let status = res.status();
        if local {
            if let Ok(v) = res.json::<Value>().await {
                if let Some(msg) = v["detail"].as_str() {
                    return Err(msg.to_owned());
                }
            }
        }
        return Err(format!(
            "Speech request failed ({status}). Check model, voice and API key."
        ));
    }
    let json_response = res
        .headers()
        .get("content-type")
        .and_then(|h| h.to_str().ok())
        .is_some_and(|s| s.contains("json"));
    let (tx, rx) = mpsc::channel(8);
    let sink_owner = play.clone();
    let output = tokio::task::spawn_blocking(move || {
        decode(
            Pipe {
                rx,
                chunk: Cursor::new(Vec::new()),
            },
            sink_owner,
        )
    });
    if json_response {
        let v = res.json::<Value>().await.map_err(|e| e.to_string())?;
        let data = v["audio"].as_str().ok_or("No audio returned by provider")?;
        tx.send(STANDARD.decode(data).map_err(|e| e.to_string())?)
            .await
            .ok();
    } else {
        while let Some(chunk) = res.chunk().await.map_err(|e| e.without_url().to_string())? {
            if !chunk.is_empty() && tx.send(chunk.to_vec()).await.is_err() {
                break;
            }
        }
    }
    drop(tx);
    output.await.map_err(|e| e.to_string())?
}
fn cloud(client: &reqwest::Client, c: &Config, text: &str) -> Result<reqwest::RequestBuilder> {
    let id = c.mode.as_str();
    let p = c.providers.get(id).ok_or("Configure this provider first")?;
    let mut req = match id {
        "fish" => {
            let mut body = json!({"text":text,"format":"mp3","latency":"balanced","prosody":{"speed":c.speed}});
            if !p.voice.is_empty() {
                body["reference_id"] = json!(p.voice);
            }
            client
                .post("https://api.fish.audio/v1/tts")
                .header("model", &p.model)
                .json(&body)
        }
        "vercel" => client
            .post("https://ai-gateway.vercel.sh/v4/ai/speech-model")
            .header("ai-model-id", &p.model)
            .header("ai-speech-model-specification-version", "4")
            .json(&json!({"text":text,"voice":p.voice,"speed":c.speed,"outputFormat":"mp3"})),
        "openrouter" | "custom" => {
            let base = if id == "openrouter" {
                "https://openrouter.ai/api/v1"
            } else {
                p.url.trim_end_matches('/')
            };
            client.post(format!("{base}/audio/speech")).json(&json!({"model":p.model,"input":text,"voice":p.voice,"speed":c.speed,"response_format":"mp3"}))
        }
        _ => return Err("Unknown provider".into()),
    };
    if p.keyed {
        let key = models::credential(id, p)?
            .get_password()
            .map_err(|_| "Could not read the saved API key")?;
        req = req.bearer_auth(key)
    }
    Ok(req)
}

struct Pipe {
    rx: mpsc::Receiver<Vec<u8>>,
    chunk: Cursor<Vec<u8>>,
}
impl Read for Pipe {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        if buf.is_empty() {
            return Ok(0);
        }
        loop {
            let n = self.chunk.read(buf)?;
            if n > 0 {
                return Ok(n);
            }
            match self.rx.blocking_recv() {
                Some(v) => self.chunk = Cursor::new(v),
                None => return Ok(0),
            }
        }
    }
}
fn wav_header(r: &mut impl Read) -> Result<(u16, u32)> {
    let mut head = [0; 8];
    r.read_exact(&mut head).map_err(|e| e.to_string())?;
    if &head[4..] != b"WAVE" {
        return Err("Invalid WAV stream".into());
    }
    let mut format = None;
    loop {
        r.read_exact(&mut head).map_err(|e| e.to_string())?;
        let n = u32::from_le_bytes(head[4..].try_into().unwrap()) as usize;
        if &head[..4] == b"data" {
            return format.ok_or("Missing WAV format".into());
        }
        if n > 1024 * 1024 {
            return Err("Invalid WAV header length".into());
        }
        let mut v = vec![0; n + n % 2];
        r.read_exact(&mut v).map_err(|e| e.to_string())?;
        if &head[..4] == b"fmt " {
            if n < 16 || v[..2] != [1, 0] || v[14..16] != [16, 0] {
                return Err("Expected 16-bit PCM".into());
            }
            let channels = u16::from_le_bytes([v[2], v[3]]);
            let rate = u32::from_le_bytes(v[4..8].try_into().unwrap());
            if !(1..=2).contains(&channels) || !(8000..=192000).contains(&rate) {
                return Err("Unsupported audio format".into());
            }
            format = Some((channels, rate));
        }
    }
}
fn decode(mut reader: Pipe, play: Arc<Playback>) -> Result<()> {
    let (_stream, handle) =
        OutputStream::try_default().map_err(|e| format!("Check audio output. {e}"))?;
    let sink = Arc::new(Sink::try_new(&handle).map_err(|e| e.to_string())?);
    *play.sink.lock().unwrap() = Some(sink.clone());
    let mut heard = false;
    let mut append = |ch: u16, rate: u32, data: Vec<i16>| {
        while sink.len() > 24 && !play.cancel.is_cancelled() {
            thread::sleep(Duration::from_millis(8))
        }
        if !data.is_empty() && !play.cancel.is_cancelled() {
            sink.append(SamplesBuffer::new(ch, rate, data));
            heard = true;
        }
    };
    let mut magic = [0; 4];
    reader
        .read_exact(&mut magic)
        .map_err(|_| "Empty audio stream")?;
    if &magic == b"RIFF" {
        let (ch, rate) = wav_header(&mut reader)?;
        let mut buf = [0; 8196];
        let mut carry = 0;
        while !play.cancel.is_cancelled() {
            let n = reader.read(&mut buf[carry..]).map_err(|e| e.to_string())?;
            if n == 0 {
                break;
            }
            let end = (n + carry) / (2 * ch as usize) * (2 * ch as usize);
            append(
                ch,
                rate,
                buf[..end]
                    .as_chunks::<2>()
                    .0
                    .iter()
                    .copied()
                    .map(i16::from_le_bytes)
                    .collect(),
            );
            buf.copy_within(end..n + carry, 0);
            carry = n + carry - end;
        }
    } else {
        decode_mp3(Cursor::new(magic).chain(reader), &play.cancel, append)?;
    }
    if !heard {
        return Err("No playable audio returned".into());
    }
    while !sink.empty() && !play.cancel.is_cancelled() {
        thread::sleep(Duration::from_millis(12))
    }
    Ok(())
}

fn decode_mp3(
    stream: impl Read + Send + Sync + 'static,
    cancel: &CancellationToken,
    mut append: impl FnMut(u16, u32, Vec<i16>),
) -> Result<()> {
    use symphonia::{
        core::{
            audio::SampleBuffer,
            codecs::Decoder,
            errors::Error,
            formats::FormatReader,
            io::{MediaSourceStream, ReadOnlySource},
        },
        default::{codecs::MpaDecoder, formats::MpaReader},
    };
    let input = MediaSourceStream::new(Box::new(ReadOnlySource::new(stream)), Default::default());
    let mut reader = MpaReader::try_new(input, &Default::default()).map_err(|e| e.to_string())?;
    let track = reader.default_track().ok_or("No MP3 track")?;
    let mut decoder =
        MpaDecoder::try_new(&track.codec_params, &Default::default()).map_err(|e| e.to_string())?;
    while !cancel.is_cancelled() {
        let packet = match reader.next_packet() {
            Ok(packet) => packet,
            Err(Error::IoError(e)) if e.kind() == io::ErrorKind::UnexpectedEof => break,
            Err(e) => return Err(e.to_string()),
        };
        let audio = decoder.decode(&packet).map_err(|e| e.to_string())?;
        let spec = *audio.spec();
        let mut samples = SampleBuffer::<i16>::new(audio.capacity() as u64, spec);
        samples.copy_interleaved_ref(audio);
        append(
            spec.channels.count() as u16,
            spec.rate,
            samples.samples().to_vec(),
        );
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reads_unknown_size_wav() {
        let bytes=b"\xff\xff\xff\xffWAVEfmt \x10\0\0\0\x01\0\x01\0\xc0\x5d\0\0\x80\xbb\0\0\x02\0\x10\0data\xff\xff\xff\xff";
        assert_eq!(wav_header(&mut &bytes[..]).unwrap(), (1, 24000));
    }
}

#[cfg(test)]
mod streaming_tests {
    use super::*;
    #[test]
    fn decodes_fragmented_mp3_without_seeking() {
        let data = include_bytes!("../tests/tone.mp3");
        let (tx, rx) = mpsc::channel(256);
        for part in data.chunks(11) {
            tx.try_send(part.to_vec()).unwrap();
        }
        drop(tx);
        let mut count = 0;
        decode_mp3(
            Pipe {
                rx,
                chunk: Cursor::new(vec![]),
            },
            &CancellationToken::new(),
            |ch, rate, samples| {
                assert_eq!((ch, rate), (1, 24000));
                count += samples.len();
            },
        )
        .unwrap();
        assert!(count >= 4000);
    }

    #[test]
    fn provider_dialects() {
        let mut cfg = Config::default();
        for id in ["fish", "openrouter", "vercel", "custom"] {
            cfg.mode = id.into();
            cfg.providers.insert(
                id.into(),
                models::Provider {
                    model: "example".into(),
                    voice: "voice-id".into(),
                    url: "http://127.0.0.1:9000/v1/".into(),
                    keyed: false,
                },
            );
            let req = cloud(&reqwest::Client::new(), &cfg, "example text")
                .unwrap()
                .build()
                .unwrap();
            let body: Value =
                serde_json::from_slice(req.body().unwrap().as_bytes().unwrap()).unwrap();
            match id {
                "fish" => {
                    assert_eq!(req.headers()["model"], "example");
                    assert_eq!(body["reference_id"], "voice-id");
                }
                "vercel" => {
                    assert_eq!(req.headers()["ai-model-id"], "example");
                    assert_eq!(body["outputFormat"], "mp3");
                }
                _ => {
                    assert_eq!(body["input"], "example text");
                    assert!(req.url().path().ends_with("/v1/audio/speech"));
                }
            }
        }
    }
}
