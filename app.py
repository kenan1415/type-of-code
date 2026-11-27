import os
import re
import sys
import time
import threading
from flask import Flask, request, render_template_string, send_file, redirect, url_for
import io
import psycopg2
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.lower().startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[11:]
elif DATABASE_URL.lower().startswith("postgresql://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[13:]

def get_conn():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL ayarlanmamış.")
    return psycopg2.connect(DATABASE_URL, sslmode="require")

def init_db():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    id SERIAL PRIMARY KEY,
                    filename VARCHAR(10) UNIQUE NOT NULL,
                    content TEXT NOT NULL DEFAULT '',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
        conn.commit()

app = Flask(__name__)

HTML = """
<!doctype html>
<html lang="tr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Type of Code</title>
</head>
<body>
  <div style="display: flex; align-items: center; gap: 10px;">
    <h2 style="margin: 0;">Type of Code</h2>
    <button type="button" id="settingsBtn" onclick="toggleSettings()" style="background: none; border: none; padding: 0; cursor: pointer;">
      <img src="https://raw.githubusercontent.com/kenan1415/type-of-code/main/cark.png" alt="Ayarlar" style="width: 28px; height: 28px; vertical-align: middle;">
    </button>
  </div><br>

  <div id="settingsModal" style="display: none; border: 1px solid #ccc; background: #f9f9f9; padding: 14px; border-radius: 6px; max-width: 420px; margin-bottom: 14px;">
    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
      <strong>Ayarlar</strong>
      <button type="button" onclick="toggleSettings()" style="cursor: pointer;">✕</button>
    </div>
  <hr style="margin: 10px 0; border: none; border-top: 1px solid #ddd;">
  <button type="button" onclick="document.getElementById('addFileInput').click()" style="font-size: 14px; padding: 6px 12px; cursor: pointer;">Add file</button>
  <input type="file" id="addFileInput" style="display: none;" onchange="handleAddFile(this)">
    <label style="display: flex; align-items: center; justify-content: space-between; cursor: pointer;">
      <span>Delete the 5-second countdown and the "Sure?" confirmation</span>
      <input type="checkbox" id="deleteConfirmToggle" checked onchange="saveDeleteSetting()">
    </label>
  </div>
  <form method="post">
    <input type="text" name="filename" value="{{ acik_dosya_adi }}" placeholder="my_file.py" maxlength="10" required style="width: 100%; max-width: 420px; font-size: 16px; padding: 8px; box-sizing: border-box;"><br><br>
    {% if acik_dosya_adi %}
      <div style="margin-bottom: 12px;">
        <button type="button" id="renameToggleBtn" onclick="toggleRenameBox()" style="font-size: 14px; padding: 6px 12px;">Change the name</button>
        <div id="renameBox" style="display: none; margin-top: 8px;">
          <input type="hidden" name="eski_dosya_adi" value="{{ acik_dosya_adi }}">
          <input type="text" name="yeni_dosya_adi" value="{{ acik_dosya_adi }}" placeholder="yeni_ad.py" maxlength="10" style="width: 100%; max-width: 280px; font-size: 15px; padding: 7px; box-sizing: border-box;">
          <button type="submit" name="action" value="rename" style="font-size: 14px; padding: 7px 14px; margin-left: 6px;">Verify</button>
        </div>
      </div>
    {% endif %}
    <textarea id="editor" name="code" rows="14" placeholder="Type" style="width: 100%; max-width: 600px; font-size: 15px; padding: 10px; box-sizing: border-box;">{{ acik_kod }}</textarea><br><br>
    <div style="margin-top: 8px; display: flex; justify-content: space-between; align-items: center; max-width: 600px;">
      <div>
        <button type="submit" style="background-color: green; color: white; border: none; border-radius: 4px; font-size: 16px; padding: 10px 18px;">Save</button>
        <button type="button" id="undoBtn" style="font-size: 16px; padding: 10px 14px; margin-left: 8px;">←</button>
        <button type="button" id="redoBtn" style="font-size: 16px; padding: 10px 14px; margin-left: 4px;">→</button>
      </div>
      {% if acik_dosya_adi %}
        <div>
          <input type="hidden" name="silinecek_dosya" value="{{ acik_dosya_adi }}">
          <button type="button" id="deleteBtn" style="background-color: #e53935; color: white; border: none; border-radius: 4px; font-size: 16px; padding: 10px 18px; cursor: pointer;">Delete</button>
        </div>
      {% endif %}
    </div>
  </form>

  <h3>files</h3>
  <ul>
    {% for f in files %}
      <li>
        <a href="/?ac={{ f }}">{{ f }}</a> —
        <a href="/dosya/{{ f }}">Download</a>
      </li>
    {% endfor %}
  </ul>
  <script>
    const editor = document.getElementById("editor");
    const undoBtn = document.getElementById("undoBtn");
    const redoBtn = document.getElementById("redoBtn");

    let history = [editor.value];
    let historyIndex = 0;

    function gecmisKaydet() {
      const val = editor.value;
      if (history[historyIndex] !== val) {
        history = history.slice(0, historyIndex + 1);
        history.push(val);
        historyIndex = history.length - 1;
      }
    }

    const DELETE_CONFIRM_KEY = "deleteConfirmEnabled";

    function isDeleteConfirmEnabled() {
      const saved = localStorage.getItem(DELETE_CONFIRM_KEY);
      return saved === null ? true : saved === "true";
    }

    function toggleSettings() {
      const modal = document.getElementById("settingsModal");
      const toggle = document.getElementById("deleteConfirmToggle");
      if (!modal) return;
      const opening = (modal.style.display !== "block");
      modal.style.display = opening ? "block" : "none";
      if (opening && toggle) {
        toggle.checked = isDeleteConfirmEnabled();
      }
    }

    function saveDeleteSetting() {
      const toggle = document.getElementById("deleteConfirmToggle");
      if (!toggle) return;
      localStorage.setItem(DELETE_CONFIRM_KEY, toggle.checked ? "true" : "false");
    }

    function refreshFileList(files) {
      const lists = document.querySelectorAll("ul");
      const fileList = lists[lists.length - 1];
      if (!fileList || !Array.isArray(files)) return;
      fileList.innerHTML = "";
      files.forEach(function (f) {
        const li = document.createElement("li");
        li.innerHTML = '<a href="/?ac=' + encodeURIComponent(f) + '">' + f + '</a> — <a href="/dosya/' + encodeURIComponent(f) + '">Download</a>';
        fileList.appendChild(li);
      });
    }

    function handleAddFile(input) {
      const file = input.files && input.files[0];
      if (!file) return;

      const reader = new FileReader();
      reader.onload = function (e) {
        const content = e.target.result || "";
        const filenameInput = document.querySelector('input[name="filename"]');
        const isAlreadyWorking = Boolean(
          "{{ acik_dosya_adi }}" ||
          (filenameInput && filenameInput.value.trim() !== "") ||
          (editor && editor.value.trim() !== "")
        );

        fetch("/upload-file", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            filename: file.name,
            content: content
          })
        })
          .then(function (res) { return res.json(); })
          .then(function (data) {
            if (data.ok) {
              refreshFileList(data.files);
              if (!isAlreadyWorking && filenameInput && editor) {
                filenameInput.value = data.filename;
                editor.value = content;
                history = [editor.value];
                historyIndex = 0;
              }
            }
          })
          .finally(function () {
            input.value = "";
          });
      };
      reader.readAsText(file, "utf-8");
    }

    function toggleRenameBox() {
      const box = document.getElementById("renameBox");
      if (!box) return;
      box.style.display = (box.style.display === "block") ? "none" : "block";
    }

    editor.addEventListener("input", gecmisKaydet);
    editor.addEventListener("change", gecmisKaydet);

    undoBtn.addEventListener("click", function () {
      gecmisKaydet();
      if (historyIndex > 0) {
        historyIndex--;
        editor.value = history[historyIndex];
      }
    });

    redoBtn.addEventListener("click", function () {
      if (historyIndex < history.length - 1) {
        historyIndex++;
        editor.value = history[historyIndex];
      }
    });

    editor.addEventListener("keydown", function (e) {
      if (e.key === '"' || e.keyCode === 222) {
        e.preventDefault();
        gecmisKaydet();
        const start = editor.selectionStart;
        const end = editor.selectionEnd;
        const val = editor.value;
        editor.value = val.slice(0, start) + '""' + val.slice(end);
        editor.selectionStart = editor.selectionEnd = start + 1;
        gecmisKaydet();
      }
    });

    const deleteBtn = document.getElementById("deleteBtn");
    if (deleteBtn) {
      let durum = "idle";
      let sayacTimer = null;
      let iptalTimer = null;

      function sifirla() {
        clearInterval(sayacTimer);
        clearTimeout(iptalTimer);
        durum = "idle";
        deleteBtn.textContent = "Delete";
        deleteBtn.style.backgroundColor = "#e53935";
        deleteBtn.style.cursor = "pointer";
      }

      deleteBtn.addEventListener("click", function () {
        if (!isDeleteConfirmEnabled()) {
          const form = document.querySelector("form");
          const hiddenAction = document.createElement("input");
          hiddenAction.type = "hidden";
          hiddenAction.name = "action";
          hiddenAction.value = "delete";
          form.appendChild(hiddenAction);
          form.submit();
          return;
        }

        if (durum === "idle") {
          durum = "counting";
          let kalan = 5;
          deleteBtn.style.backgroundColor = "#8b0000";
          deleteBtn.style.cursor = "not-allowed";
          deleteBtn.textContent = kalan;

          sayacTimer = setInterval(function () {
            kalan--;
            if (kalan > 0) {
              deleteBtn.textContent = kalan;
            } else {
              clearInterval(sayacTimer);
              durum = "ready";
              deleteBtn.textContent = "Sure?";
              deleteBtn.style.cursor = "pointer";

              iptalTimer = setTimeout(function () {
                sifirla();
              }, 10000);
            }
          }, 1000);
        } else if (durum === "ready") {
          clearTimeout(iptalTimer);
          const form = document.querySelector("form");
          const hiddenAction = document.createElement("input");
          hiddenAction.type = "hidden";
          hiddenAction.name = "action";
          hiddenAction.value = "delete";
          form.appendChild(hiddenAction);
          form.submit();
        }
      });
    }
  </script>
</body>
</html>
"""

def guvenli_dosya_adi(ad):
    ad = os.path.basename(ad.strip())
    ad = re.sub(r"[^a-zA-Z0-9._-]", "_", ad)
    ad = ad[:10]
    return ad or "kod.txt"

def tum_dosya_adlari():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT filename FROM files ORDER BY filename ASC;")
            return [row[0] for row in cur.fetchall()]

def dosya_getir(ad):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT filename, content FROM files WHERE filename = %s;", (ad,))
            return cur.fetchone()

def dosya_kaydet(ad, icerik):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO files (filename, content, updated_at)
                VALUES (%s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (filename)
                DO UPDATE SET content = EXCLUDED.content, updated_at = CURRENT_TIMESTAMP;
            """, (ad, icerik))
        conn.commit()

def dosya_yeniden_adlandir(eski_ad, yeni_ad, icerik):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO files (filename, content, updated_at)
                VALUES (%s, %s, CURRENT_TIMESTAMP)
                ON CONFLICT (filename)
                DO UPDATE SET content = EXCLUDED.content, updated_at = CURRENT_TIMESTAMP;
            """, (yeni_ad, icerik))
            if eski_ad and eski_ad != yeni_ad:
                cur.execute("DELETE FROM files WHERE filename = %s;", (eski_ad,))
        conn.commit()

def dosya_sil(ad):
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM files WHERE filename = %s;", (ad,))
        conn.commit()

@app.route("/", methods=["GET", "POST"])
def index():
    init_db()
    if request.method == "POST":
        islem = request.form.get("action", "save")
        kod = request.form.get("code", "")

        if islem == "delete":
            silinecek = guvenli_dosya_adi(request.form.get("silinecek_dosya", ""))
            dosya_sil(silinecek)
            return redirect(url_for("index"))

        if islem == "rename":
            eski_ad = guvenli_dosya_adi(request.form.get("eski_dosya_adi", ""))
            yeni_ad = guvenli_dosya_adi(request.form.get("yeni_dosya_adi", ""))
            dosya_yeniden_adlandir(eski_ad, yeni_ad, kod)
            return render_template_string(
                HTML,
                files=tum_dosya_adlari(),
                acik_dosya_adi=yeni_ad,
                acik_kod=kod,
            )

        dosya_adi = guvenli_dosya_adi(request.form.get("filename", ""))
        dosya_kaydet(dosya_adi, kod)
        return render_template_string(
            HTML,
            files=tum_dosya_adlari(),
            acik_dosya_adi=dosya_adi,
            acik_kod=kod,
        )

    acik_dosya_adi = ""
    acik_kod = ""
    istenen = request.args.get("ac", "")
    if istenen:
        guvenli = guvenli_dosya_adi(istenen)
        kayit = dosya_getir(guvenli)
        if kayit:
            acik_dosya_adi = kayit["filename"]
            acik_kod = kayit["content"]

    return render_template_string(
        HTML,
        files=tum_dosya_adlari(),
        acik_dosya_adi=acik_dosya_adi,
        acik_kod=acik_kod,
    )

@app.route("/dosya/<path:filename>")
def dosya_goster(filename):
    guvenli = guvenli_dosya_adi(filename)
    kayit = dosya_getir(guvenli)
    if not kayit:
        return "Dosya bulunamadı.", 404
    buf = io.BytesIO(kayit["content"].encode("utf-8"))
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=kayit["filename"])

@app.route("/upload-file", methods=["POST"])
def upload_file():
    init_db()
    veri = request.get_json(silent=True) or {}
    dosya_adi = guvenli_dosya_adi(veri.get("filename", ""))
    icerik = veri.get("content", "")
    if not isinstance(icerik, str):
        icerik = str(icerik)
    dosya_kaydet(dosya_adi, icerik)
    return {"ok": True, "filename": dosya_adi, "files": tum_dosya_adlari()}

def dosya_degisimi_izle(dosya_yolu, kontrol_suresi=5):
    son_degisiklik = os.path.getmtime(dosya_yolu)
    while True:
        time.sleep(kontrol_suresi)
        try:
            guncel_zaman = os.path.getmtime(dosya_yolu)
            if guncel_zaman != son_degisiklik:
                son_degisiklik = guncel_zaman
                os.execv(sys.executable, [sys.executable] + sys.argv)
        except OSError:
            pass

if __name__ == "__main__":
    threading.Thread(target=dosya_degisimi_izle, args=(__file__, 5), daemon=True).start()
    port = int(os.environ.get("PORT", 15912))
    app.run(host="0.0.0.0", port=port, debug=False)
