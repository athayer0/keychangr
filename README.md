# keychangr

Upload a sheet-music PDF, pick a target key, download a transposed PDF.

## Prerequisites

### Poppler (required for PDF rasterization)

**macOS:**
```bash
brew install poppler
```

**Ubuntu / Debian:**
```bash
sudo apt install poppler-utils
```

**Windows:**
Download the latest poppler Windows binary from https://github.com/oschwartz10612/poppler-windows/releases,
extract it, and add the `bin/` folder to your `PATH`.

---

## Install Python dependencies

```bash
pip install -r requirements.txt
```

---

## Run

```bash
uvicorn main:app --reload
```

Then open http://localhost:8000 in your browser.

---

## Notes

- Phase 1 uses a **mock OMR**: every page is replaced with a 4-bar C major scale before transposition.
  Real OMR (oemer) will be wired in during Phase 2.
- Max upload: 20 MB, 10 pages.
- Temp files are deleted 60 seconds after the first download.
