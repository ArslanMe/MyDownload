from yt_dlp import YoutubeDL

def mostrar_progreso(d):
    if d["status"] == "downloading":
        print(f"\r{d.get('_percent_str', '')} a {d.get('_speed_str', '')}", end="")
    elif d["status"] == "finished":
        print("\nDescarga terminada, procesando...")

opciones = {
    "outtmpl": "descargas/%(title)s.%(ext)s",
    "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]",
    "merge_output_format": "mp4",
    "progress_hooks": [mostrar_progreso],
}

url = input("Pega el enlace: ")
with YoutubeDL(opciones) as ydl:
    ydl.download([url])