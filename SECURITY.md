# Seguridad / Security

## Reportar una vulnerabilidad

No abras un issue público. Usa **Security › Report a vulnerability** en este repositorio
(GitHub private vulnerability reporting): el reporte solo lo ve el mantenedor. Incluye la versión
(`pyproject.toml` o el nombre de la release), cómo reproducirlo y qué impacto tiene. Respondo en cuanto pueda;
es un proyecto personal sin plazos garantizados.

Do not open a public issue. Use **Security › Report a vulnerability** in this repository (GitHub private
vulnerability reporting). Include the version, steps to reproduce and the impact.

## Versiones con soporte

Solo la última release recibe arreglos. / Only the latest release gets fixes.

## Lo que conviene saber

- **El companion no tiene autenticación.** Por defecto escucha solo en `127.0.0.1:8765`, así que nada fuera de tu
  PC puede usarlo. Si pones `COMPANION_HOST=0.0.0.0` en `.env`, **cualquier equipo de tu red** puede mandarle audio,
  pedir traducciones y hacer hablar a tu voz clonada. Úsalo solo en una red de confianza y vuelve a `127.0.0.1`
  cuando no lo necesites.
- **El panel (`http://127.0.0.1:8765/`) es solo de tu PC.** Responde 403 a otros equipos aunque
  `COMPANION_HOST=0.0.0.0`, a direcciones que no sean `127.0.0.1`/`localhost` (contra DNS rebinding) y, para
  cualquier cambio (ajustes, glosario, voces, reiniciar), a peticiones sin el token que el companion pone en la
  página en cada arranque o con un `Origin` ajeno. No envía cabeceras CORS. `COMPANION_HOST` no se puede cambiar
  desde el panel. Los endpoints `/v1/*` de Cicada siguen sin autenticación.
- **Tu voz y tus datos no salen de tu PC.** El audio, el texto, las actas y las muestras de `voices/` se procesan en
  local. Las únicas conexiones a internet son descargas: al instalar y la primera vez que se carga cada modelo.
  Lo que el instalador baja directamente (uv, llama.cpp, el modelo de actas y VB-Cable) se verifica contra un
  SHA-256 fijo en `installer/install-deps.ps1`. Los paquetes de Python vienen de PyPI (y PyTorch de
  download.pytorch.org) con pip, y Whisper, la voz y OPUS-MT de Hugging Face; esos confían en HTTPS y en esos
  servicios, sin un hash propio del proyecto.
- **El instalador no está firmado** (todavía). Comprueba su SHA-256 contra `SHA256SUMS.txt` de la release antes de
  ejecutarlo:
  ```powershell
  Get-FileHash .\Cicada-Companion-Setup.exe -Algorithm SHA256
  ```

- **The companion has no authentication.** It listens on `127.0.0.1` only by default; `COMPANION_HOST=0.0.0.0`
  exposes it, including your cloned voice, to every device on your network.
- **The panel at `http://127.0.0.1:8765/` is local only.** It answers 403 to other machines (even with
  `COMPANION_HOST=0.0.0.0`), to foreign `Host` names, and to changes without the per-run token or with a foreign
  `Origin`. `COMPANION_HOST` cannot be changed from it. Cicada's `/v1/*` endpoints still have no authentication.
- **Your audio, text and voice samples stay on your PC.** Only downloads reach the internet. Files the installer
  fetches itself (uv, llama.cpp, the notes model, VB-Cable) are checked against a pinned SHA-256; Python packages
  (pip) and the Whisper, voice and OPUS-MT models (Hugging Face) rely on HTTPS and those services.
- **The installer is not code-signed yet.** Check its SHA-256 against the release's `SHA256SUMS.txt`.
