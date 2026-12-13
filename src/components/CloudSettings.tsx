import { useState } from "react";
import { Cloud, Eye, EyeOff, KeyRound, ShieldCheck } from "lucide-react";
import { providers, type Config, type Save } from "../studio";
export function CloudSettings({
  config,
  save,
}: {
  config: Config;
  save: Save;
}) {
  const [chosen, choose] = useState(
    config.mode === "local" ? "fish" : config.mode,
  );
  return (
    <div className="settings">
      <p>Choose a provider to read selected text using its speech API.</p>
      <div className="provider-grid">
        {Object.entries(providers).map(([id, p]) => (
          <button
            key={id}
            aria-pressed={id === chosen}
            onClick={() => choose(id)}
          >
            <Cloud />
            {p.name}
            {id === config.mode && <i className="light" />}
          </button>
        ))}
      </div>
      <ProviderForm key={chosen} config={config} id={chosen} save={save} />
    </div>
  );
}
function ProviderForm({
  config,
  id,
  save,
}: {
  config: Config;
  id: string;
  save: Save;
}) {
  const saved = config.providers[id];
  const [p, edit] = useState(
    saved || { ...providers[id], url: "", keyed: false },
  );
  const [secret, key] = useState(""),
    [visible, show] = useState(false),
    [busy, wait] = useState(false),
    [notice, set] = useState("");
  const active = config.mode === id;
  async function submit(activate: boolean, forget = false) {
    wait(true);
    const ok = await save(
      {
        providers: { ...config.providers, [id]: p },
        mode: activate ? id : config.mode,
      },
      { provider: id, secret, forget },
    );
    if (ok) {
      key("");
      set(
        forget ? "Key removed" : activate ? "Cloud reading enabled" : "Saved",
      );
    }
    wait(false);
  }
  return (
    <section className="panel">
      <h2>{providers[id].name}</h2>
      <p className="inline">
        <ShieldCheck /> Secrets are stored in the OS keychain.
      </p>
      {id === "custom" && (
        <label>
          Base URL
          <input
            value={p.url}
            placeholder="https://example.com/v1"
            onChange={(e) => edit({ ...p, url: e.target.value })}
          />
        </label>
      )}
      <label>
        API key
        <div className="keybox">
          <KeyRound />
          <input
            type={visible ? "text" : "password"}
            autoComplete="off"
            placeholder={
              saved?.keyed
                ? "Saved · enter a new key to replace"
                : id === "custom"
                  ? "Optional for private endpoints"
                  : "Enter API key"
            }
            value={secret}
            onChange={(e) => {
              key(e.target.value);
              set("");
            }}
          />
          <button
            className="icon"
            aria-label={visible ? "Hide key" : "Show key"}
            onClick={() => show(!visible)}
          >
            {visible ? <EyeOff /> : <Eye />}
          </button>
        </div>
      </label>
      <div className="grid grid-cols-2 gap-4">
        <label>
          Model ID
          <input
            value={p.model}
            onChange={(e) => edit({ ...p, model: e.target.value })}
          />
        </label>
        <label>
          {id === "fish" ? "Reference ID (optional)" : "Voice ID"}
          <input
            value={p.voice}
            onChange={(e) => edit({ ...p, voice: e.target.value })}
          />
        </label>
      </div>
      <p>
        When active, your selected text is sent to this provider. Usage charges
        may apply.
      </p>
      <div className="form-actions">
        {saved?.keyed && (
          <button
            className="danger"
            disabled={busy}
            onClick={() => submit(false, true)}
          >
            Remove key
          </button>
        )}
        <span role="status">{notice}</span>
        <div className="grow" />
        {!active && (
          <button
            className="secondary"
            disabled={busy}
            onClick={() => submit(false)}
          >
            Save
          </button>
        )}
        <button
          disabled={busy}
          className="primary"
          onClick={() => submit(true)}
        >
          {active ? "Save changes" : "Save & activate"}
        </button>
      </div>
    </section>
  );
}
