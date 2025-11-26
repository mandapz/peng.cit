import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import os
import sys

# ====== KONFIGURASI GLOBAL ======
DELIM = "<<<END>>>"              # penanda akhir teks
DEFAULT_STEGO_FILENAME = "stego_output.png"


# ====== FUNGSI BANTU STEGANO ======
def text_to_bits(text: str) -> str:
    return ''.join(f'{ord(c):08b}' for c in text)


def bits_to_text(bits: str) -> str:
    chars = []
    for i in range(0, len(bits), 8):
        byte = bits[i:i + 8]
        if len(byte) < 8:
            break
        chars.append(chr(int(byte, 2)))
    return ''.join(chars)


def encode_lsb_to_image(image: Image.Image, secret_text: str) -> Image.Image:
    """
    Menyisipkan secret_text ke dalam image menggunakan LSB.
    Mengembalikan citra stegano (PIL.Image).
    """
    text_full = secret_text + DELIM
    bits = text_to_bits(text_full)

    img = image.convert("RGB").copy()
    pixels = img.load()
    width, height = img.size

    kapasitas = width * height * 3
    if len(bits) > kapasitas:
        raise ValueError(
            f"Teks terlalu panjang! Butuh {len(bits)} bit, kapasitas hanya {kapasitas} bit."
        )

    bit_idx = 0
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]

            if bit_idx < len(bits):
                r = (r & ~1) | int(bits[bit_idx])
                bit_idx += 1
            if bit_idx < len(bits):
                g = (g & ~1) | int(bits[bit_idx])
                bit_idx += 1
            if bit_idx < len(bits):
                b = (b & ~1) | int(bits[bit_idx])
                bit_idx += 1

            pixels[x, y] = (r, g, b)

            if bit_idx >= len(bits):
                break
        if bit_idx >= len(bits):
            break

    return img


def decode_lsb_from_image(image: Image.Image) -> str:
    """
    Mengembalikan teks yang tersimpan di dalam citra (PIL.Image) menggunakan LSB.
    """
    img = image.convert("RGB")
    pixels = img.load()
    width, height = img.size

    bits = ""
    for y in range(height):
        for x in range(width):
            r, g, b = pixels[x, y]
            bits += str(r & 1)
            bits += str(g & 1)
            bits += str(b & 1)

    text = bits_to_text(bits)
    end_idx = text.find(DELIM)
    if end_idx == -1:
        return text
    return text[:end_idx]


def make_bit_table(image: Image.Image, max_rows: int = 18) -> str:
    """
    Membuat string tabel bit / RGB dari beberapa piksel pertama.
    Format: "no  rrrrrrrr : gggggggg bbbbbbbb"
    """
    img = image.convert("RGB")
    pixels = img.load()
    width, height = img.size

    total_pixels = width * height
    rows = min(max_rows, total_pixels)

    lines = []
    for i in range(rows):
        x = i % width
        y = i // width
        r, g, b = pixels[x, y]
        r_bits = f"{r:08b}"
        g_bits = f"{g:08b}"
        b_bits = f"{b:08b}"
        lines.append(f"{i+1:2d} {r_bits} : {g_bits} {b_bits}")
    return "\n".join(lines)


# ====== KELAS GUI ======
class SteganoApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Pengolahan Citra - Steganografi (LSB)")
        self.root.geometry("1200x600")
        self.root.minsize(1100, 550)

        self.font_normal = ("Segoe UI", 10)
        self.font_title = ("Segoe UI", 10, "bold")

        # state citra
        self.original_img = None   # PIL Image
        self.stego_img = None      # PIL Image
        self.tk_ori = None         # ImageTk
        self.tk_stego = None

        self.build_ui()

    # ===== UI LAYOUT =====
    def build_ui(self):
        # toolbar atas
        toolbar = ttk.Frame(self.root, padding=5)
        toolbar.pack(fill="x")

        btn_load_sample = ttk.Button(toolbar, text="Load Sample", command=self.load_sample)
        btn_open_image = ttk.Button(toolbar, text="Open Image...", command=self.open_image)
        btn_save_stego = ttk.Button(toolbar, text="Save Stegano...", command=self.save_stego)
        btn_open_pdf = ttk.Button(toolbar, text="Open Material PDF", command=self.open_pdf)

        btn_load_sample.pack(side="left", padx=(0, 5))
        btn_open_image.pack(side="left", padx=5)
        btn_save_stego.pack(side="left", padx=5)
        btn_open_pdf.pack(side="left", padx=5)

        # frame utama 3 kolom
        main = ttk.Frame(self.root, padding=5)
        main.pack(fill="both", expand=True)

        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)
        main.columnconfigure(2, weight=1)
        main.rowconfigure(0, weight=1)

        # -------- kolom kiri: citra asli + bit ----------
        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

        ttk.Label(left, text="Citra Asli", font=self.font_title).pack()
        self.label_ori_img = ttk.Label(left, relief="solid")
        self.label_ori_img.pack(pady=5, fill="both", expand=True)

        frame_bits_ori = ttk.LabelFrame(left, text="Bit / RGB (Asli)")
        frame_bits_ori.pack(fill="both", expand=False, pady=(5, 0))

        self.text_bits_ori = tk.Text(frame_bits_ori, height=10, width=40,
                                     font=("Consolas", 9))
        self.text_bits_ori.pack(fill="both", expand=True)
        self.text_bits_ori.insert("1.0", "(belum ada citra)")
        self.text_bits_ori.config(state="disabled")

        # -------- kolom tengah: teks & output ----------
        center = ttk.Frame(main)
        center.grid(row=0, column=1, sticky="nsew", padx=5)

        self.label_info = ttk.Label(center, text="Tidak ada citra.",
                                    font=self.font_normal)
        self.label_info.pack(pady=(0, 5))

        ttk.Label(center, text="Input / Stegano Text", font=self.font_title).pack(
            anchor="w"
        )
        self.text_input = tk.Text(center, height=8, font=("Consolas", 10))
        self.text_input.pack(fill="both", expand=False)
        self.text_input.bind("<KeyRelease>", self.update_char_count)

        self.label_chars = ttk.Label(center, text="0 karakter", font=self.font_normal)
        self.label_chars.pack(anchor="w", pady=(2, 5))

        # tombol proses
        btn_frame_mid = ttk.Frame(center)
        btn_frame_mid.pack(pady=5)

        self.btn_process = ttk.Button(btn_frame_mid, text="Process Stegano Text",
                                      command=self.process_stegano)
        self.btn_extract = ttk.Button(btn_frame_mid, text="Extract Teks dari Hasil",
                                      command=self.extract_from_stego)

        self.btn_process.pack(side="left", padx=5)
        self.btn_extract.pack(side="left", padx=5)

        # output
        ttk.Label(center, text="Output (contoh bit awal)", font=self.font_title).pack(
            anchor="w", pady=(10, 0)
        )
        self.text_output = tk.Text(center, height=6, font=("Consolas", 10))
        self.text_output.pack(fill="both", expand=True)
        self.text_output.insert("1.0", "Extracted text:\n")
        self.text_output.config(state="normal")

        # -------- kolom kanan: citra stegano + bit ----------
        right = ttk.Frame(main)
        right.grid(row=0, column=2, sticky="nsew", padx=(5, 0))

        ttk.Label(right, text="Citra Hasil Stegano", font=self.font_title).pack()
        self.label_stego_img = ttk.Label(right, relief="solid")
        self.label_stego_img.pack(pady=5, fill="both", expand=True)

        frame_bits_stego = ttk.LabelFrame(right, text="Bit / RGB (Hasil)")
        frame_bits_stego.pack(fill="both", expand=False, pady=(5, 0))

        self.text_bits_stego = tk.Text(frame_bits_stego, height=10, width=40,
                                       font=("Consolas", 9))
        self.text_bits_stego.pack(fill="both", expand=True)
        self.text_bits_stego.insert("1.0", "(belum ada citra)")
        self.text_bits_stego.config(state="disabled")

    # ====== HANDLER TOMBOL ======
    def load_sample(self):
        """
        Misal mencari file 'sample.png' di folder yang sama.
        Kalau tidak ada, jatuh ke Open Image biasa.
        """
        script_dir = os.path.dirname(os.path.abspath(__file__))
        sample_path = os.path.join(script_dir, "sample.png")
        if os.path.exists(sample_path):
            self.load_image_from_path(sample_path)
        else:
            messagebox.showinfo(
                "Info",
                "File 'sample.png' tidak ditemukan.\nSilakan pilih citra secara manual."
            )
            self.open_image()

    def open_image(self):
        path = filedialog.askopenfilename(
            title="Pilih citra",
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.bmp")]
        )
        if not path:
            return
        self.load_image_from_path(path)

    def load_image_from_path(self, path):
        try:
            img = Image.open(path)
        except Exception as e:
            messagebox.showerror("Error", f"Gagal membuka citra:\n{e}")
            return

        self.original_img = img
        self.stego_img = None

        # tampilkan citra asli
        self.show_image_on_label(img, self.label_ori_img, is_original=True)
        self.label_stego_img.config(image="", text="")
        self.tk_stego = None

        # update info kapasitas
        w, h = img.size
        total_pixels = w * h
        capacity_bits = total_pixels * 3
        capacity_chars = capacity_bits // 8
        self.label_info.config(
            text=f"{w} x {h} = {total_pixels} pixel   |   "
                 f"Kapasitas: {capacity_bits} bit ≈ {capacity_chars} char"
        )

        # update bit table asli
        bits_text = make_bit_table(img)
        self.text_bits_ori.config(state="normal")
        self.text_bits_ori.delete("1.0", tk.END)
        self.text_bits_ori.insert("1.0", bits_text)
        self.text_bits_ori.config(state="disabled")

        # kosongkan bit table stego
        self.text_bits_stego.config(state="normal")
        self.text_bits_stego.delete("1.0", tk.END)
        self.text_bits_stego.insert("1.0", "(belum ada hasil stegano)")
        self.text_bits_stego.config(state="disabled")

        # reset output
        self.text_output.delete("1.0", tk.END)
        self.text_output.insert("1.0", "Extracted text:\n")

    def save_stego(self):
        if self.stego_img is None:
            messagebox.showwarning("Peringatan", "Belum ada citra stegano untuk disimpan.")
            return

        path = filedialog.asksaveasfilename(
            title="Simpan Citra Stegano",
            defaultextension=".png",
            initialfile=DEFAULT_STEGO_FILENAME,
            filetypes=[("PNG Image", "*.png"), ("All Files", "*.*")]
        )
        if not path:
            return
        try:
            self.stego_img.save(path)
            messagebox.showinfo("Berhasil", f"Citra stegano berhasil disimpan ke:\n{path}")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal menyimpan citra:\n{e}")

    def open_pdf(self):
        path = filedialog.askopenfilename(
            title="Pilih file PDF",
            filetypes=[("PDF Files", "*.pdf")]
        )
        if not path:
            return

        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                os.system(f'open "{path}"')
            else:
                os.system(f'xdg-open "{path}"')
        except Exception as e:
            messagebox.showerror("Error", f"Gagal membuka PDF:\n{e}")

    # ====== LOGIKA PROSES ======
    def show_image_on_label(self, img: Image.Image, label: ttk.Label, is_original: bool):
        img_copy = img.copy()
        img_copy.thumbnail((350, 300))
        tk_img = ImageTk.PhotoImage(img_copy)
        label.config(image=tk_img)
        if is_original:
            self.tk_ori = tk_img
        else:
            self.tk_stego = tk_img

    def update_char_count(self, event=None):
        text = self.text_input.get("1.0", tk.END)
        length = len(text.rstrip("\n"))
        self.label_chars.config(text=f"{length} karakter")

    def process_stegano(self):
        if self.original_img is None:
            messagebox.showwarning("Peringatan", "Silakan buka citra terlebih dahulu.")
            return

        secret_text = self.text_input.get("1.0", tk.END).rstrip("\n")
        if not secret_text.strip():
            messagebox.showwarning("Peringatan", "Teks rahasia belum diisi.")
            return

        try:
            stego_img = encode_lsb_to_image(self.original_img, secret_text)
        except Exception as e:
            messagebox.showerror("Error", f"Gagal melakukan steganografi:\n{e}")
            return

        self.stego_img = stego_img

        # tampilkan citra stegano
        self.show_image_on_label(stego_img, self.label_stego_img, is_original=False)

        # update bit tabel stego
        bits_text = make_bit_table(stego_img)
        self.text_bits_stego.config(state="normal")
        self.text_bits_stego.delete("1.0", tk.END)
        self.text_bits_stego.insert("1.0", bits_text)
        self.text_bits_stego.config(state="disabled")

        messagebox.showinfo("Berhasil", "Teks berhasil disisipkan ke citra (stegano dibuat).")

    def extract_from_stego(self):
        if self.stego_img is None:
            messagebox.showwarning(
                "Peringatan",
                "Belum ada citra stegano. Lakukan proses steganografi terlebih dahulu."
            )
            return

        try:
            extracted = decode_lsb_from_image(self.stego_img)
        except Exception as e:
            messagebox.showerror("Error", f"Gagal mengekstrak teks:\n{e}")
            return

        self.text_output.delete("1.0", tk.END)
        self.text_output.insert("1.0", "Extracted text:\n" + extracted)


# ====== MAIN ======
if __name__ == "__main__":
    root = tk.Tk()
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    app = SteganoApp(root)
    root.mainloop()