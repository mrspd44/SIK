import os
from flask import Flask, render_template, redirect, url_for, flash, request, session, jsonify, send_from_directory, g, make_response
from functools import wraps
from datetime import datetime, date, timedelta
import uuid # Untuk menghasilkan ID unik
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from mysql.connector import Error
import json
from io import StringIO # Digunakan untuk membaca CSV dari memori
import csv # Digunakan untuk memparsing CSV
from werkzeug.utils import secure_filename # Digunakan untuk mengamankan nama file
import pytz # Import pytz untuk penanganan zona waktu
# Tambahkan di bagian import yang sudah ada
from collections import defaultdict # Untuk mengelompokkan event kalender
import random # Tambahkan baris ini

# --- Inisialisasi Aplikasi Flask (HANYA SEKALI) ---
# Secara eksplisit definisikan static_folder dan template_folder
app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = 'your_strong_secret_key_here_ganti_ini_dengan_unik'

# --- Konfigurasi Folder Unggahan ---
# Konfigurasi Unggah File Proyek
UPLOAD_FOLDER_PROJECT_FILES = os.path.join(app.root_path, 'static', 'uploads', 'project_files')
# Konfigurasi Unggah File Tugas
UPLOAD_FOLDER_TASK_FILES = os.path.join(app.root_path, 'static', 'uploads', 'task_files')
# Konfigurasi untuk unggahan file lokal (untuk pengumuman dan foto profil)
UPLOAD_FOLDER_ANNOUNCEMENTS = os.path.join(app.root_path, 'static', 'uploads', 'announcements')
UPLOAD_FOLDER_PROFILE_PICS = os.path.join(app.root_path, 'static', 'uploads', 'profile_pics')

app.config['UPLOAD_FOLDER_PROJECT_FILES'] = UPLOAD_FOLDER_PROJECT_FILES
app.config['UPLOAD_FOLDER_TASK_FILES'] = UPLOAD_FOLDER_TASK_FILES
app.config['UPLOAD_FOLDER_ANNOUNCEMENTS'] = UPLOAD_FOLDER_ANNOUNCEMENTS
app.config['UPLOAD_FOLDER_PROFILE_PICS'] = UPLOAD_FOLDER_PROFILE_PICS

# Pastikan semua folder upload ada
if not os.path.exists(UPLOAD_FOLDER_PROJECT_FILES):
    os.makedirs(UPLOAD_FOLDER_PROJECT_FILES)
if not os.path.exists(UPLOAD_FOLDER_TASK_FILES):
    os.makedirs(UPLOAD_FOLDER_TASK_FILES)
if not os.path.exists(UPLOAD_FOLDER_ANNOUNCEMENTS):
    os.makedirs(UPLOAD_FOLDER_ANNOUNCEMENTS)
if not os.path.exists(UPLOAD_FOLDER_PROFILE_PICS):
    os.makedirs(UPLOAD_FOLDER_PROFILE_PICS)

# --- Ekstensi File yang Diizinkan ---
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'csv'}
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'} # Ekstensi gambar

# Fungsi helper untuk memeriksa ekstensi file yang diizinkan
def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def is_image_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in IMAGE_EXTENSIONS

# Fungsi helper untuk menentukan URL foto profil yang benar
def get_profile_picture_url(profile_pic_filename, gender):
    # DEBUG: Cetak nilai yang masuk ke fungsi
    # print(f"DEBUG get_profile_picture_url: filename='{profile_pic_filename}', gender='{gender}'")

    # Pastikan profile_pic_filename bukan None dan bukan string kosong
    if profile_pic_filename and profile_pic_filename.strip():
        # Prioritas 1: Gunakan foto yang diunggah pengguna
        generated_url = url_for('static', filename=f'uploads/profile_pics/{profile_pic_filename}')
        # print(f"DEBUG get_profile_picture_url: Generated URL for uploaded pic: {generated_url}")
        return generated_url
    elif gender == 'Laki-laki':
        # Prioritas 2: Ikon laki-laki
        generated_url = url_for('static', filename='img/profile/default_male.png')
        # print(f"DEBUG get_profile_picture_url: Generated URL for male default: {generated_url}")
        return generated_url
    elif gender == 'Perempuan':
        # Prioritas 2: Ikon perempuan
        generated_url = url_for('static', filename='img/profile/default_female.png')
        # print(f"DEBUG get_profile_picture_url: Generated URL for female default: {generated_url}")
        return generated_url
    else:
        # Prioritas 3: Ikon default umum
        generated_url = url_for('static', filename='img/profile/undraw_profile.svg')
        # print(f"DEBUG get_profile_picture_url: Generated URL for general default: {generated_url}")
        return generated_url

# Rute Debug untuk memeriksa serving file statis dari uploads/profile_pics
@app.route('/debug-profile-pic/<filename>')
def debug_profile_pic(filename):
    try:
        # Pastikan ini mengarah ke folder yang benar
        directory = app.config['UPLOAD_FOLDER_PROFILE_PICS']
        print(f"DEBUG_SERVE: Menerima permintaan untuk {filename} dari direktori: {directory}")
        return send_from_directory(directory, filename)
    except Exception as e:
        print(f"ERROR_SERVE: Gagal menyajikan file {filename}: {e}")
        return f"Error serving file: {e}", 404

# --- Fungsi baru untuk mengambil daftar semua karyawan ---
def get_all_employees():
    """
    Mengambil daftar semua karyawan dari database.
    Berguna untuk mengisi dropdown Manajer/Atasan.
    """
    employees = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name, jabatan FROM employees ORDER BY name")
            employees = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_all_employees: Gagal mengambil data karyawan: {e}")
        finally:
            if conn:
                conn.close()
    return employees

# Fungsi helper untuk mendapatkan daftar karyawan (id dan nama) untuk dropdown
# INI ADALAH FUNGSI UMUM UNTUK MENGAMBIL SEMUA KARYAWAN.
def get_all_employees_general_dropdown(): # NAMA FUNGSI DIUBAH
    employees = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name FROM employees ORDER BY name ASC")
            employees = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_all_employees_general_dropdown: Gagal mengambil data karyawan untuk dropdown: {e}")
        finally:
            if conn:
                conn.close()
    return employees

# Fungsi helper untuk mendapatkan nama-nama bulan
def get_month_names():
    return [
        {'value': 1, 'name': 'Januari'},
        {'value': 2, 'name': 'Februari'},
        {'value': 3, 'name': 'Maret'},
        {'value': 4, 'name': 'April'},
        {'value': 5, 'name': 'Mei'},
        {'value': 6, 'name': 'Juni'},
        {'value': 7, 'name': 'Juli'},
        {'value': 8, 'name': 'Agustus'},
        {'value': 9, 'name': 'September'},
        {'value': 10, 'name': 'Oktober'},
        {'value': 11, 'name': 'November'},
        {'value': 12, 'name': 'Desember'}
    ]

# Fungsi untuk memuat data pengguna ke objek global 'g'
@app.before_request
def load_user_data():
    g.user = None
    g.current_user_display_name = "Guest"
    g.current_user_display_jabatan = "N/A"
    g.current_user_profile_picture = url_for('static', filename='img/undraw_profile.svg') # Default profile pic

    if 'logged_in' in session and session['logged_in']:
        user_id = session.get('user_id')
        print(f"DEBUG load_user_data: User ID from session: {user_id}")

        conn = get_mysql_connection()
        if conn:
            try:
                cursor = conn.cursor(dictionary=True)
                # Ambil employee_id dari tabel users
                cursor.execute("SELECT id, username, role, employee_id FROM users WHERE id = %s", (user_id,))
                user_data = cursor.fetchone()

                # *** NEW DEBUG PRINT ***
                print(f"DEBUG load_user_data: Raw user_data from DB: {user_data}")

                if user_data:
                    g.user = user_data # g.user sekarang adalah dictionary
                    g.current_user_display_name = user_data.get('username', 'Pengguna')
                    g.current_user_display_jabatan = user_data.get('role', 'N/A').replace('_', ' ').title()

                    # Pastikan employee_id disimpan ke session di sini
                    if user_data.get('employee_id'):
                        session['employee_id'] = str(user_data['employee_id'])
                        print(f"DEBUG load_user_data: Employee ID set in session from user_data: {session['employee_id']}")
                    else:
                        session['employee_id'] = None
                        print("DEBUG load_user_data: Employee ID is None in user_data (from DB).")

                    # Sekarang ambil employee_id dari session (yang baru saja kita set atau sudah ada)
                    employee_id_from_session = session.get('employee_id')
                    print(f"DEBUG load_user_data: Employee ID from session (after update): {employee_id_from_session}")

                    # Jika ada employee_id, ambil nama dan jabatan dari tabel employees
                    if employee_id_from_session:
                        # KOREKSI: Ubah 'profile_picture' menjadi 'profile_pic_url'
                        cursor.execute("SELECT name, jabatan, profile_pic_url FROM employees WHERE id = %s", (employee_id_from_session,))
                        employee_data = cursor.fetchone()
                        if employee_data:
                            g.current_user_display_name = employee_data.get('name', g.current_user_display_name)
                            g.current_user_display_jabatan = employee_data.get('jabatan', g.current_user_display_jabatan)

                            profile_pic_filename = employee_data.get('profile_pic_url')
                            if profile_pic_filename:
                                # *** PERBAIKAN: Pastikan URL menunjuk ke folder yang benar ***
                                # Gabungkan path folder ('uploads/profile_pics/') dengan nama file
                                full_profile_path = f'uploads/profile_pics/{profile_pic_filename}'
                                g.current_user_profile_picture = url_for('static', filename=full_profile_path)
                                print(f"DEBUG load_user_data: Profile picture URL set to: {g.current_user_profile_picture}")
                            else:
                                # Gambar default berdasarkan jenis kelamin jika tidak ada gambar yang diunggah
                                gender = employee_data.get('jenis_kelamin')
                                if gender and gender.lower() == 'perempuan':
                                    g.current_user_profile_picture = url_for('static', filename='img/profile/default_female.png')
                                elif gender and gender.lower() == 'laki-laki':
                                    g.current_user_profile_picture = url_for('static', filename='img/profile/default_male.png')
                                # Jika jenis kelamin tidak diketahui, gunakan default umum
                                print("DEBUG load_user_data: No custom profile picture, using gender-based default.")

            except Error as e:
                print(f"Error loading user data: {e}")
            finally:
                if conn:
                    conn.close()

# NEW HELPER FUNCTION: Calculate Roster Leave Information
# Fungsi ini menghitung informasi cuti roster berdasarkan tanggal masuk, jabatan, dan golongan karyawan.
# Mengembalikan dictionary dengan detail jatah cuti roster, progres siklus, dan jadwal mendatang.
def calculate_roster_leave_info(hire_date, jabatan, golongan, current_date=None, num_future_cycles=3):
    if current_date is None:
        current_date = date.today()

    # --- DEBUGGING INTERNAL START ---
    print(f"\nDEBUG calculate_roster_leave_info for: {jabatan} ({golongan}) - Hire Date: {hire_date}")
    # --- DEBUGGING INTERNAL END ---

    # Jika data dasar tidak lengkap, kembalikan info tidak memenuhi syarat
    if not hire_date or not jabatan:
        print(f"DEBUG: hire_date ({hire_date}) or jabatan ({jabatan}) is missing. Eligible: False")
        return {
            "eligible": False,
            "rule": "Data masa kerja atau jabatan tidak lengkap.",
            "work_cycle_weeks": 0,
            "leave_duration_weeks": 0,
            "leave_duration_days": 0,
            "current_cycle_progress_weeks": 0,
            "next_scheduled_leave_info": None,
            "upcoming_scheduled_leaves": [],
            "total_roster_leaves_earned": 0
        }

    # Hitung masa kerja dalam tahun untuk menentukan aturan roster
    masa_kerja_years = (current_date - hire_date).days / 365.25
    # --- DEBUGGING INTERNAL START ---
    print(f"DEBUG: masa_kerja_years: {masa_kerja_years:.2f}")
    # --- DEBUGGING INTERNAL END ---


    roster_work_weeks = None
    roster_leave_weeks = 2 # Cuti roster selalu 2 minggu (14 hari)
    roster_travel_days = 2 # Tambahan 2 hari perjalanan
    leave_duration_days = (roster_leave_weeks * 7) + roster_travel_days # Total durasi cuti dalam hari (14 + 2 = 16 hari)

    jabatan_lower = jabatan.lower()
    golongan_lower = golongan.lower() if golongan else ''

    rule_applied = "Tidak memiliki jatah cuti roster berdasarkan golongan ini."

    # --- DEBUGGING INTERNAL START ---
    print(f"DEBUG: jabatan_lower: '{jabatan_lower}', golongan_lower: '{golongan_lower}'")
    # --- DEBUGGING INTERNAL END ---

    # Logika penentuan jatah cuti roster berdasarkan jabatan dan masa kerja
    if "manajer" in jabatan_lower:
        roster_work_weeks = 8
        rule_applied = f"Manajer (termasuk Junior/Middle): 8 minggu kerja, {roster_leave_weeks} minggu cuti + {roster_travel_days} hari perjalanan."
        print(f"DEBUG: Matched 'manajer'. roster_work_weeks: {roster_work_weeks}")
    elif "supervisor" in jabatan_lower:
        if masa_kerja_years < 1:
            roster_work_weeks = 10
            rule_applied = f"Supervisor (Tahun Pertama): 10 minggu kerja, {roster_leave_weeks} minggu cuti + {roster_travel_days} hari perjalanan."
            print(f"DEBUG: Matched 'supervisor' (first year). roster_work_weeks: {roster_work_weeks}")
        else:
            roster_work_weeks = 8
            rule_applied = f"Supervisor (Setelah Tahun Pertama): 8 minggu kerja, {roster_leave_weeks} minggu cuti + {roster_travel_days} hari perjalanan."
            print(f"DEBUG: Matched 'supervisor' (after first year). roster_work_weeks: {roster_work_weeks}")
    elif "foreman" in jabatan_lower or "crew" in golongan_lower: # 'Crew' diasumsikan masuk kategori Foreman
        if masa_kerja_years < 1:
            roster_work_weeks = 12
            rule_applied = f"Foreman/Crew (Tahun Pertama): 12 minggu kerja, {roster_leave_weeks} minggu cuti + {roster_travel_days} hari perjalanan."
            print(f"DEBUG: Matched 'foreman'/'crew' (first year). roster_work_weeks: {roster_work_weeks}")
        else:
            roster_work_weeks = 10
            rule_applied = f"Foreman/Crew (Setelah Tahun Pertama): 10 minggu kerja, {roster_leave_weeks} minggu cuti + {roster_travel_days} hari perjalanan."
            print(f"DEBUG: Matched 'foreman'/'crew' (after first year). roster_work_weeks: {roster_work_weeks}")

    # Jika tidak ada aturan roster yang cocok, kembalikan info tidak memenuhi syarat
    if roster_work_weeks is None:
        print(f"DEBUG: No roster rule matched. Eligible: False. Rule: {rule_applied}")
        return {
            "eligible": False,
            "rule": rule_applied,
            "work_cycle_weeks": 0,
            "leave_duration_weeks": roster_leave_weeks,
            "leave_duration_days": leave_duration_days,
            "current_cycle_progress_weeks": 0,
            "next_scheduled_leave_info": None,
            "upcoming_scheduled_leaves": [],
            "total_roster_leaves_earned": 0
        }

    # --- Hitung Jadwal Cuti Roster Tetap dan Progres Siklus ---
    upcoming_scheduled_leaves = []
    next_scheduled_leave_info = None
    current_cycle_progress_weeks = 0
    total_roster_leaves_earned = 0

    # Titik awal perhitungan siklus adalah hire_date
    current_cycle_start_date = hire_date
    cycle_index = 0 # Indeks siklus, dimulai dari 0

    # Loop untuk memproyeksikan jadwal cuti roster
    # Loop akan berjalan hingga menemukan num_future_cycles yang akan datang
    # atau mencapai batas waktu (misal: 5 tahun ke depan) untuk mencegah loop tak terbatas
    while len(upcoming_scheduled_leaves) < num_future_cycles + 5: # Tambahkan buffer untuk memastikan kita menemukan cukup siklus
        # Hitung tanggal mulai dan berakhir cuti roster terjadwal untuk siklus ini
        scheduled_leave_start = current_cycle_start_date + timedelta(weeks=roster_work_weeks)
        scheduled_leave_end = scheduled_leave_start + timedelta(days=leave_duration_days - 1)

        # Jika cuti terjadwal ini sudah lewat sepenuhnya
        if scheduled_leave_end < current_date:
            total_roster_leaves_earned += 1
            current_cycle_start_date = scheduled_leave_end + timedelta(days=1) # Mulai siklus kerja berikutnya dari hari setelah cuti terjadwal berakhir
            cycle_index += 1
            continue # Lanjut ke siklus berikutnya

        # Jika tanggal saat ini berada di dalam periode cuti terjadwal ini
        elif scheduled_leave_start <= current_date <= scheduled_leave_end:
            if next_scheduled_leave_info is None: # Hanya set jika belum ada info cuti terdekat
                next_scheduled_leave_info = {
                    "start_date": scheduled_leave_start,
                    "end_date": scheduled_leave_end,
                    "stage_number": total_roster_leaves_earned + 1,
                    "status": "Sedang Cuti Roster",
                    "notification_due": False
                }
            # Hitung progres dalam minggu dari awal siklus kerja saat ini
            current_cycle_progress_days = (current_date - current_cycle_start_date).days
            current_cycle_progress_weeks = current_cycle_progress_days // 7

            # Tambahkan ke daftar cuti mendatang jika belum mencapai batas
            if len(upcoming_scheduled_leaves) < num_future_cycles:
                upcoming_scheduled_leaves.append({
                    "start_date": scheduled_leave_start,
                    "end_date": scheduled_leave_end,
                    "stage_number": total_roster_leaves_earned + 1
                })
            total_roster_leaves_earned += 1
            current_cycle_start_date = scheduled_leave_end + timedelta(days=1)
            cycle_index += 1
            # Jika sudah menemukan cukup siklus mendatang dan sudah lewat tanggal saat ini, bisa berhenti
            if len(upcoming_scheduled_leaves) >= num_future_cycles:
                break

        # Jika cuti terjadwal ini masih di masa depan
        else: # scheduled_leave_start > current_date
            # Hitung progres dalam minggu untuk siklus kerja saat ini (sebelum cuti terjadwal ini)
            current_cycle_progress_days = (current_date - current_cycle_start_date).days
            current_cycle_progress_weeks = current_cycle_progress_days // 7

            # Tentukan apakah notifikasi diperlukan (2 minggu sebelum cuti terjadwal)
            days_until_next_scheduled_leave = (scheduled_leave_start - current_date).days

            if next_scheduled_leave_info is None: # Jika belum ada cuti terjadwal terdekat yang diidentifikasi
                next_scheduled_leave_info = {
                    "start_date": scheduled_leave_start,
                    "end_date": scheduled_leave_end,
                    "stage_number": total_roster_leaves_earned + 1,
                    "status": "Terjadwal",
                    "notification_due": False
                }
                if 0 <= days_until_next_scheduled_leave <= 14:
                    next_scheduled_leave_info["notification_due"] = True
                    next_scheduled_leave_info["status"] = f"Akan Datang ({days_until_next_scheduled_leave} hari lagi)"

            # Tambahkan ke daftar cuti mendatang jika belum mencapai batas
            if len(upcoming_scheduled_leaves) < num_future_cycles:
                upcoming_scheduled_leaves.append({
                    "start_date": scheduled_leave_start,
                    "end_date": scheduled_leave_end,
                    "stage_number": total_roster_leaves_earned + 1
                })
            total_roster_leaves_earned += 1
            current_cycle_start_date = scheduled_leave_end + timedelta(days=1)
            cycle_index += 1
            # Jika sudah menemukan cukup siklus mendatang, bisa berhenti
            if len(upcoming_scheduled_leaves) >= num_future_cycles:
                break

        # Batas keamanan untuk mencegah loop tak terbatas jika logika tanggal tidak sempurna
        if cycle_index > 20: # Misal, proyeksikan maksimal 20 siklus ke depan
            break

    # Jika setelah loop, next_scheduled_leave_info masih None, berarti karyawan belum mencapai siklus kerja pertama mereka
    # atau berada di tengah siklus kerja pertama mereka sebelum cuti roster pertama terjadwal.
    if next_scheduled_leave_info is None and roster_work_weeks:
        current_cycle_progress_days = (current_date - hire_date).days
        current_cycle_progress_weeks = current_cycle_progress_days // 7

        # Proyeksikan cuti pertama
        scheduled_leave_start = hire_date + timedelta(weeks=roster_work_weeks)
        scheduled_leave_end = scheduled_leave_start + timedelta(days=leave_duration_days - 1)

        days_until_next_scheduled_leave = (scheduled_leave_start - current_date).days

        next_scheduled_leave_info = {
            "start_date": scheduled_leave_start,
            "end_date": scheduled_leave_end,
            "stage_number": 1,
            "status": "Terjadwal",
            "notification_due": False
        }
        if 0 <= days_until_next_scheduled_leave <= 14:
            next_scheduled_leave_info["notification_due"] = True
            next_scheduled_leave_info["status"] = f"Akan Datang ({days_until_next_scheduled_leave} hari lagi)"

        if len(upcoming_scheduled_leaves) == 0: # Tambahkan jika belum ada
             upcoming_scheduled_leaves.append({
                "start_date": scheduled_leave_start,
                "end_date": scheduled_leave_end,
                "stage_number": 1
            })


    # Sortir dan potong daftar cuti mendatang
    upcoming_scheduled_leaves.sort(key=lambda x: x['start_date'])
    upcoming_scheduled_leaves = upcoming_scheduled_leaves[:num_future_cycles]


    final_result = {
        "eligible": roster_work_weeks is not None,
        "rule": rule_applied,
        "work_cycle_weeks": roster_work_weeks,
        "leave_duration_weeks": roster_leave_weeks,
        "leave_duration_days": leave_duration_days, # Sekarang 16 hari
        "current_cycle_progress_weeks": current_cycle_progress_weeks,
        "next_scheduled_leave_info": next_scheduled_leave_info,
        "upcoming_scheduled_leaves": upcoming_scheduled_leaves,
        "total_roster_leaves_earned": total_roster_leaves_earned
    }
    # --- DEBUGGING INTERNAL START ---
    print(f"DEBUG: Final roster_info for {jabatan}: {final_result['eligible']}, Rule: {final_result['rule']}")
    # --- DEBUGGING INTERNAL END ---
    return final_result

# Fungsi untuk mendapatkan daftar peran yang tersedia untuk modal pengguna
def get_available_roles_for_modal():
    # Anda bisa mengambil ini dari database jika Anda memiliki tabel peran,
    # atau mengembalikannya sebagai daftar statis.
    # Contoh daftar statis:
    return [
        {'id': 'admin', 'name': 'Admin'},
        {'id': 'hrd', 'name': 'HRD'},
        {'id': 'manager', 'name': 'Manager'},
        {'id': 'karyawan', 'name': 'Karyawan'}
    ]

# Fungsi helper untuk mendapatkan daftar karyawan yang belum memiliki akun pengguna
def get_unlinked_employees_for_modal():
    conn = get_mysql_connection()
    unlinked_employees = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Query untuk mengambil karyawan yang ID-nya TIDAK ada di kolom employee_id tabel users
            cursor.execute("""
                SELECT e.id, e.name
                FROM employees e
                LEFT JOIN users u ON e.id = u.employee_id
                WHERE u.employee_id IS NULL
                ORDER BY e.name ASC
            """)
            unlinked_employees = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_unlinked_employees_for_modal: Gagal mengambil karyawan yang belum tertaut: {e}")
        finally:
            conn.close()
    return unlinked_employees

# Fungsi helper untuk mendapatkan semua divisi (digunakan di dropdown)
def get_all_divisions():
    conn = get_mysql_connection()
    divisions = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name FROM divisions ORDER BY name ASC")
            divisions = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_all_divisions: {e}")
        finally:
            conn.close()
    return divisions

# Fungsi helper untuk mendapatkan semua departemen (digunakan di dropdown)
def get_all_departments():
    conn = get_mysql_connection()
    departments = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name, division_id FROM departments ORDER BY name ASC")
            departments = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_all_departments: {e}")
        finally:
            conn.close()
    return departments

# Fungsi helper untuk mendapatkan daftar karyawan yang berperan sebagai manajer (untuk dropdown)
def get_employees_eligible_as_managers(): # NAMA FUNGSI DIUBAH DAN LOGIKA DIPERBAIKI
    conn = get_mysql_connection()
    managers = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Mengambil ID dan Nama dari tabel employees untuk karyawan yang memiliki peran 'manager' di tabel users
            cursor.execute("""
                SELECT e.id, e.name
                FROM employees e
                JOIN users u ON e.id = u.employee_id
                WHERE u.role = 'manager' AND u.status = 'active'
                ORDER BY e.name ASC
            """)
            managers = cursor.fetchall()
        except Error as e:
            print(f"ERROR get_employees_eligible_as_managers: Gagal mengambil data manajer: {e}")
        finally:
            conn.close()
    return managers

# --- Konfigurasi MySQL Database ---
MYSQL_CONFIG = {
    'host': '127.0.0.1',
    'port': 3306,
    'user': 'root',
    'password': '#123321',
    'database': 'sik_db'
}

# --- Helpers ---
# Tambahkan logging untuk debugging
import logging
logging.basicConfig(level=logging.DEBUG)

def is_valid_uuid(uuid_to_test, version=4):
    try:
        uuid_obj = uuid.UUID(uuid_to_test, version=version)
    except ValueError:
        return False
    return str(uuid_obj) == uuid_to_test

def get_user_info(user_id):
    """
    Mengambil informasi lengkap pengguna dari tabel users dan employees.
    Menggunakan JOIN untuk mendapatkan data manager_id yang diperlukan.
    """
    user_info = None
    conn = get_mysql_connection()
    if conn and is_valid_uuid(user_id):
        try:
            cursor = conn.cursor(dictionary=True)
            # Query SQL yang diperbaiki untuk mengambil data yang benar
            cursor.execute("""
                SELECT
                    u.id,
                    u.username,
                    u.role,
                    e.id AS employee_id,
                    e.division_id,
                    e.department_id,
                    e.name,
                    e.manager_id
                FROM users u
                JOIN employees e ON u.employee_id = e.id
                WHERE u.id = %s
            """, (user_id,))
            user_info = cursor.fetchone()
        except Error as e:
            print(f"ERROR get_user_info: Gagal mengambil data user: {e}")
        finally:
            if conn:
                conn.close()
    return user_info

# --- Konstanta Aplikasi ---
# PASTIKAN BAGIAN INI ADA DI app.py ANDA
ANNUAL_LEAVE_ENTITLEMENT = 12 # Jatah cuti tahunan default
ROSTER_LEAVE_DURATION_DAYS = 16 # Durasi cuti roster dalam hari (termasuk perjalanan)
ROSTER_WORK_CYCLE_WEEKS = 12 # Siklus kerja untuk cuti roster dalam minggu
ROSTER_LEAVE_CITIES = ['site bentawak'] # Kota yang berhak cuti roster
ANNUAL_LEAVE_CITIES = ['dki jakarta', 'site bentawak', 'ketapang', 'batam'] # Kota yang berhak cuti tahunan

# --- Helper Functions (Fungsi Pembantu) ---
def get_mysql_connection():
    conn = None

# Fungsi untuk membuat koneksi database MySQL
def get_mysql_connection():
    try:
        conn = mysql.connector.connect(**MYSQL_CONFIG)
        # print("DEBUG: Koneksi MySQL berhasil!") # Nonaktifkan ini untuk mengurangi log yang terlalu banyak
        return conn
    except Error as e:
        print(f"ERROR: Koneksi MySQL gagal: {e}")
        return None

css_version = datetime.now().strftime('%Y%m%d%H%M%S')
USER_ROLES = ['admin', 'hrd', 'manager', 'karyawan']

# Didefinisikan secara global agar bisa diakses di berbagai fungsi
ANNUAL_LEAVE_CITIES = ['dki jakarta', 'ketapang', 'batam']
ROSTER_LEAVE_CITIES = ['site bentawak']

# Fungsi untuk mendapatkan data user dari MySQL
def get_user_data(user_id):
    if not user_id:
        return None
    conn = get_mysql_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()
        return user_data
    except Error as e:
        print(f"ERROR: Koneksi MySQL gagal: {e}")
        return None
    finally:
        if conn:
            conn.close()

# Fungsi untuk mendapatkan detail user berdasarkan ID
def get_user_by_id(user_id):
    conn = get_mysql_connection()
    user = None
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Mengambil semua kolom, termasuk employee_id
            cursor.execute("SELECT * FROM employees WHERE id = %s", (user_id,))
            user = cursor.fetchone()
        except Error as e:
            print(f"Error mengambil user: {e}")
        finally:
            if conn:
                conn.close()
    return user

# Fungsi untuk memeriksa login
# def login_required(f):
#     @wraps(f)
#     def decorated_function(*args, **kwargs):
#         if 'logged_in' not in session or not session['logged_in']:
#             flash('Anda harus login untuk mengakses halaman ini.', 'danger')
#             return redirect(url_for('login'))
#         return f(*args, **kwargs)
#     return decorated_function

# Fungsi untuk memeriksa peran pengguna
#def role_required(allowed_roles):
#    def decorator(f):
#        @wraps(f)
#        def decorated_function(*args, **kwargs):
#            if 'role' not in session or session['role'] not in allowed_roles:
#                flash('Anda tidak memiliki izin untuk mengakses halaman ini.', 'danger')
#                if 'role' in session: # Pastikan role ada di session
#                    return redirect(url_for(f'{session["role"]}_dashboard'))
#                else:
#                    return redirect(url_for('login')) # Jika tidak ada role, kembali ke login
#            return f(*args, **kwargs)
#        return decorated_function
#    return decorator

# --- DEKORATOR UNTUK OTENTIKASI DAN OTORISASI ---
#def login_required(f):
#    @wraps(f)
#    def decorated_function(*args, **kwargs):
#        if 'user_id' not in session:
#            flash('Anda harus login terlebih dahulu.', 'warning')
#            return redirect(url_for('login'))
#        user = get_user_data(session['user_id']) # get_user_data mengembalikan dict
#        if not user:
#            flash('Sesi tidak valid, silakan login kembali.', 'danger')
#            session.pop('user_id', None)
#            return redirect(url_for('login'))
#        g.user = user # g.user sekarang adalah dict
        # Pastikan g.current_user_display_name dan g.current_user_display_jabatan diinisialisasi
        # dengan nilai default jika kolom 'name' atau 'jabatan' tidak ada di tabel users
        # Ambil nama karyawan terhubung jika ada
#        employee_name = None
#        employee_jabatan = None
#        conn = get_mysql_connection()
#        if conn and g.user.get('employee_id'): # Akses dengan .get() atau ['key']
#            try:
#                cursor = conn.cursor(dictionary=True)
#                cursor.execute("SELECT name, jabatan FROM employees WHERE id = %s", (g.user['employee_id'],)) # Akses dengan ['key']
#                emp_info = cursor.fetchone()
#                if emp_info:
#                    employee_name = emp_info['name']
#                    employee_jabatan = emp_info['jabatan']
#            except Error as e:
#                print(f"ERROR: Gagal mengambil data karyawan terhubung: {e}")
#            finally:
#                if conn:
#                    conn.close()

#        g.current_user_display_name = employee_name if employee_name else g.user.get('username', 'Pengguna') # Akses dengan .get()
#        g.current_user_display_jabatan = employee_jabatan if employee_jabatan else g.user.get('role', 'Tidak Diketahui').capitalize() # Akses dengan .get()
#        return f(*args, **kwargs)
#    return decorated_function

# --- Decorator untuk role_required ---
#def role_required(roles):
#    def decorator(f):
#        @wraps(f)
#        def decorated_function(*args, **kwargs):
#            if 'user_id' not in session:
#                flash('Anda harus login terlebih dahulu.', 'warning')
#                return redirect(url_for('login'))
#            user = get_user_data(session['user_id']) # get_user_data mengembalikan dict
#            if not user or user.get('role') not in roles: # Akses dengan .get()
#                flash('Anda tidak memiliki izin untuk mengakses halaman ini.', 'danger')
#                return redirect(url_for('index')) # Redirect ke index jika tidak ada izin
#            g.user = user # g.user sekarang adalah dict
#            return f(*args, **kwargs)
#        return decorated_function
#    return decorator

# --- Dekorator Kustom ---
# Dekorator untuk memeriksa apakah pengguna sudah login dan memiliki peran yang benar
def role_required(role='all'):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Periksa apakah sesi 'logged_in' ada
            if 'logged_in' not in session or not session['logged_in']:
                flash('Anda harus login untuk mengakses halaman ini.', 'warning')
                return redirect(url_for('login'))

            # Periksa apakah 'user_id' ada di sesi
            if 'user_id' not in session:
                flash('Sesi tidak valid, silakan login kembali.', 'danger')
                session.pop('logged_in', None)
                session.pop('user_id', None)
                return redirect(url_for('login'))

            user_role = session.get('role')
            # Periksa peran pengguna jika role tidak disetel ke 'all'
            if role != 'all' and user_role not in role:
                flash('Anda tidak memiliki izin untuk mengakses halaman ini.', 'danger')
                return redirect(url_for('dashboard'))

            # Simpan data user di global context 'g'
            g.user = {
                'id': session['user_id'],
                'role': session['role'],
                'name': session['name']
            }

            # Ambil data karyawan terhubung jika ada
            employee_name = None
            employee_jabatan = None
            conn = get_mysql_connection()
            if conn:
                try:
                    cursor = conn.cursor(dictionary=True)
                    # Menggunakan `user_id` dari sesi untuk mengambil data karyawan
                    cursor.execute("SELECT * FROM employees WHERE id = %s", (session['user_id'],))
                    emp_info = cursor.fetchone()
                    if emp_info:
                        employee_name = emp_info['name']
                        employee_jabatan = emp_info['jabatan']
                except Error as e:
                    print(f"ERROR: Gagal mengambil data karyawan terhubung: {e}")
                finally:
                    conn.close()

            g.current_user_display_name = employee_name if employee_name else 'Pengguna'
            g.current_user_display_jabatan = employee_jabatan if employee_jabatan else 'Jabatan Tidak Diketahui'

            # Mendefinisikan 'current_user_role' untuk digunakan di template
            g.current_user_role = user_role

            return f(*args, **kwargs)
        return decorated_function
    return decorator

# --- Fungsi untuk mengambil informasi pengguna yang sedang login ---
def get_user_info():
    if 'user_id' in session:
        conn = get_mysql_connection()
        if conn:
            try:
                cursor = conn.cursor(dictionary=True)
                cursor.execute("SELECT id, name, username, role, division_id, department_id, manager_id FROM employees WHERE id = %s", (session['user_id'],))
                user = cursor.fetchone()
                return user
            except Error as e:
                print(f"ERROR get_user_info: {e}")
            finally:
                conn.close()
    return None

# --- Fungsi untuk mendapatkan ID HRD dan Manager Area ---
def get_hrd_and_site_manager_ids():
    hrd_id = None
    site_manager_id = None
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Ambil ID HRD pertama yang ditemukan
            cursor.execute("SELECT id FROM employees WHERE role = 'hrd' LIMIT 1")
            hrd_row = cursor.fetchone()
            if hrd_row:
                hrd_id = hrd_row['id']

            # Ambil ID Manager Area pertama yang ditemukan
            cursor.execute("SELECT id FROM employees WHERE role = 'site_manager' LIMIT 1")
            site_manager_row = cursor.fetchone()
            if site_manager_row:
                site_manager_id = site_manager_row['id']
        except Error as e:
            print(f"ERROR get_hrd_and_site_manager_ids: {e}")
        finally:
            conn.close()
    return hrd_id, site_manager_id

# Fungsi untuk mengambil data karyawan
def get_employees():
    employees = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, name FROM employees")
            employees = cursor.fetchall()
        except Error as e:
            print(f"Error mengambil karyawan: {e}")
        finally:
            if conn:
                conn.close()
    return employees

# Fungsi pembantu untuk mendapatkan nilai string dengan aman dari baris CSV
def get_csv_string(row, key):
    """Mendapatkan nilai string dengan aman dari baris CSV, menangani None dan menghapus spasi."""
    value = row.get(key)
    return str(value).strip() if value is not None else ''

# --- HELPER FUNCTION (baru) ---
def get_izin_by_id(izin_id):
    izin = None
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            query = "SELECT * FROM permissions WHERE id = %s"
            cursor.execute(query, (izin_id,))
            izin = cursor.fetchone()
        except Error as e:
            print(f"ERROR get_izin_by_id: {e}")
        finally:
            conn.close()
    return izin

# Tambahkan fungsi ini di app.py untuk memeriksa file
def check_template_file_existence(template_name):
    # Dapatkan jalur absolut dari folder template
    template_dir = os.path.join(app.root_path, 'templates')
    file_path = os.path.join(template_dir, template_name)

    print(f"DEBUG_FILE: Mencoba mencari file di: {file_path}")
    if os.path.exists(file_path):
        print(f"DEBUG_FILE: File {template_name} DITEMUKAN di jalur yang diharapkan.")
        # Coba baca kontennya sedikit untuk memastikan bisa diakses
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content_preview = f.read(50) # Baca 50 karakter pertama
                print(f"DEBUG_FILE: Konten awal file: {content_preview}")
        except Exception as e:
            print(f"DEBUG_FILE: Gagal membaca file {template_name}: {e}")
        return True
    else:
        print(f"DEBUG_FILE: File {template_name} TIDAK DITEMUKAN di jalur yang diharapkan.")
        return False

# Fungsi untuk mengambil semua karyawan aktif (untuk dropdown tim proyek)
def get_all_employees():
    employees = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Pastikan kolom 'gender' diambil
            # Mengambil semua kolom yang diperlukan untuk get_profile_picture_url
            cursor.execute("SELECT id, name, email, phone, gender, profile_pic_url FROM employees ORDER BY name ASC")
            employees = cursor.fetchall()
            for employee in employees:
                # Tambahkan profile_picture_url yang sudah diproses
                employee['profile_picture_url'] = get_profile_picture_url(employee.get('profile_pic_url'), employee.get('gender'))
        except Error as e:
            print(f"ERROR get_all_employees: Gagal mengambil data karyawan: {e}")
        finally:
            if conn:
                conn.close()
    return employees

# Fungsi Render Halaman Proyek Generik
def render_project_page(): # Nama fungsi yang benar
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    projects_data = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            # Mengambil semua proyek dari tabel projects dengan kolom baru dan nama pemimpin proyek
            cursor.execute("""
                SELECT p.id, p.project_name, p.description, p.start_date, p.end_date, p.status, p.progress_percentage,
                       p.client_company, p.budget, p.total_expenses, p.estimated_duration_days,
                       e.name AS project_leader_name,
                       e.profile_pic_url AS project_leader_profile_pic_url, -- Ambil profile_pic_url pemimpin proyek
                       e.gender AS project_leader_gender -- Ambil gender pemimpin proyek
                FROM projects p
                LEFT JOIN employees e ON p.project_leader_id = e.id
                ORDER BY p.start_date DESC
            """)
            raw_projects = cursor.fetchall()

            for project in raw_projects:
                # Format tanggal
                project['start_date_formatted'] = project['start_date'].strftime('%d %b %Y') if project['start_date'] else 'N/A'
                project['end_date_formatted'] = project['end_date'].strftime('%d %b %Y') if project['end_date'] else 'N/A'

                # Format mata uang
                project['budget_formatted'] = f"Rp {project['budget']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                project['total_expenses_formatted'] = f"Rp {project['total_expenses']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

                # Ambil anggota tim untuk proyek ini (pastikan profile_pic_url dan gender diambil)
                cursor.execute("""
                    SELECT e.id AS employee_id, e.name AS employee_name, e.profile_pic_url, e.gender
                    FROM project_members pm
                    JOIN employees e ON pm.employee_id = e.id
                    WHERE pm.project_id = %s
                    ORDER BY e.name ASC
                """, (project['id'],))
                raw_members = cursor.fetchall()

                processed_members = []
                for member in raw_members:
                    # Gunakan fungsi helper untuk mendapatkan URL foto profil yang benar
                    member['profile_picture_url'] = get_profile_picture_url(member.get('profile_pic_url'), member.get('gender'))
                    processed_members.append(member)

                project['team_members'] = processed_members

                # NEW: Proses foto profil pemimpin proyek
                project['project_leader_profile_pic_url'] = get_profile_picture_url(
                    project.get('project_leader_profile_pic_url'),
                    project.get('project_leader_gender')
                )

                projects_data.append(project)

        except Error as e:
            print(f"ERROR render_project_page: Gagal mengambil data proyek dari MySQL: {e}")
            flash(f"Gagal memuat data proyek: {e}", "danger")
        finally:
            if conn:
                conn.close()

    return render_template(f'{current_user_role}/proyek_page.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           projects=projects_data,
                           css_version=css_version,
                           now=datetime.now())

# Fungsi untuk menghitung dan memperbarui progress_percentage proyek
def update_project_progress(project_id):
    conn = get_mysql_connection()
    if not conn:
        print("ERROR update_project_progress: Koneksi database gagal.")
        return

    try:
        cursor = conn.cursor(dictionary=True)

        # Hitung total tugas untuk proyek ini
        cursor.execute("SELECT COUNT(*) AS total_tasks FROM tasks WHERE project_id = %s", (project_id,))
        total_tasks = cursor.fetchone()['total_tasks']

        if total_tasks == 0:
            new_progress = 0
        else:
            # Hitung tugas yang berstatus 'Done'
            cursor.execute("SELECT COUNT(*) AS done_tasks FROM tasks WHERE project_id = %s AND status = 'Done'", (project_id,))
            done_tasks = cursor.fetchone()['done_tasks']

            new_progress = int((done_tasks / total_tasks) * 100)

        # Update progress_percentage di tabel projects
        cursor.execute("UPDATE projects SET progress_percentage = %s WHERE id = %s", (new_progress, project_id))
        conn.commit()
        print(f"DEBUG: Progres proyek {project_id} diperbarui menjadi {new_progress}%")
    except Error as e:
        conn.rollback()
        print(f"ERROR update_project_progress: Gagal memperbarui progres proyek: {e}")
    finally:
        if conn and conn.is_connected():
            conn.close()

# Fungsi untuk mengambil tugas-tugas berdasarkan project_id
def get_project_tasks(project_id):
    tasks = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT t.id, t.task_name, t.description, t.assigned_to, e.name AS assigned_to_name, t.due_date, t.status, t.priority
                FROM tasks t
                LEFT JOIN employees e ON t.assigned_to = e.id
                WHERE t.project_id = %s
                ORDER BY t.due_date ASC, t.status ASC
            """, (project_id,))
            tasks = cursor.fetchall()
            for task in tasks:
                task['due_date_formatted'] = task['due_date'].strftime('%d %B %Y') if task['due_date'] else 'N/A'
        except Error as e:
            print(f"ERROR get_project_tasks: Gagal mengambil daftar tugas: {e}")
        finally:
            if conn:
                conn.close()
    return tasks


# ------------------------------------------------------------------------------------------------- #
# --- Rute Aplikasi Dimulai Di Sini ---
# ------------------------------------------------------------------------------------------------- #
@app.route('/')
def index():
    if 'user_id' in session:
        user = get_user_data(session['user_id']) # get_user_data mengembalikan dict
        if user:
            # Menggunakan f-string untuk mendapatkan nama endpoint yang dinamis
            return redirect(url_for(f'{user["role"]}_dashboard')) # Akses dengan ['key']
        else:
            session.pop('user_id', None) # Hapus sesi tidak valid
            flash('Sesi tidak valid, silakan login kembali.', 'danger')
            return redirect(url_for('login'))
    return redirect(url_for('login'))

# Rute Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_mysql_connection()
        if conn:
            try:
                cursor = conn.cursor(dictionary=True)
                # BARIS INI YANG AKAN DIUBAH: Ganti 'password_hash' menjadi 'password'
                cursor.execute("SELECT id, username, password, role, employee_id FROM users WHERE username = %s", (username,))
                user = cursor.fetchone()

                print(f"DEBUG login: Raw user data from DB during login: {user}")

                # BARIS INI JUGA AKAN DIUBAH: Ganti 'password_hash' menjadi 'password'
                if user and check_password_hash(user['password'], password): # Menggunakan user['password']
                    session['logged_in'] = True
                    session['user_id'] = str(user['id'])
                    session['username'] = user['username']
                    session['role'] = user['role']

                    if user.get('employee_id'):
                        session['employee_id'] = str(user['employee_id'])
                        print(f"DEBUG login: Employee ID set in session during login: {session['employee_id']}")
                    else:
                        session['employee_id'] = None
                        print("DEBUG login: Employee ID is None for this user during login.")

                    flash('Berhasil login!', 'success')
                    return redirect(url_for(f'{user["role"]}_dashboard'))
                else:
                    flash('Login gagal. Periksa username dan password Anda.', 'danger')
            except Error as e:
                print(f"Error during login: {e}")
                flash(f"Terjadi kesalahan saat login: {str(e)}", "danger")
            finally:
                if conn:
                    conn.close()
    return render_template('common/login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Anda telah berhasil logout.', 'info')
    return redirect(url_for('login'))

# ------------------------------------------------------------------------------------------------- #
# --- Rute Dashboard untuk Setiap Peran ---
# ------------------------------------------------------------------------------------------------- #
@app.route('/admin/dashboard')
@login_required
@role_required(['admin'])
def admin_dashboard():
    return render_dashboard_content()

@app.route('/hrd/dashboard')
@login_required
@role_required(['hrd'])
def hrd_dashboard():
    return render_dashboard_content()

@app.route('/manager/dashboard')
@login_required
@role_required(['manager'])
def manager_dashboard():
    return render_dashboard_content()

@app.route('/karyawan/dashboard')
@login_required
@role_required(['karyawan'])
def karyawan_dashboard():
    return render_dashboard_content()

# --- Render Konten Dashboard Generik ---
def render_dashboard_content():
    current_user_data = g.user # Sudah diatur oleh login_required
    current_user_display_name = g.current_user_display_name # Dari g
    current_user_display_jabatan = g.current_user_display_jabatan # Dari g
    current_user_role = current_user_data.get('role')

    total_employees_count = 0
    site_bentawak_count = 0
    total_divisions_count = 0
    total_departments_count = 0
    birthdays_this_month = []
    latest_announcements = []
    current_month_annual_leaves = []
    current_month_roster_leaves = []
    pending_leave_applications_count = 0 # Inisialisasi untuk karyawan

    # Data untuk kalender (akan diformat ulang untuk FullCalendar)
    fullcalendar_events = []

    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            # Data Umum untuk Semua Dashboard (Admin, HRD, Manager, Karyawan)
            # Ambil Total Karyawan
            cursor.execute("SELECT COUNT(id) AS total FROM employees")
            total_employees_count = cursor.fetchone()['total']

            # Ambil Total Divisi
            cursor.execute("SELECT DISTINCT name FROM divisions") # Ambil dari tabel divisions
            divisions_set = {row['name'].strip() for row in cursor.fetchall()}
            total_divisions_count = len(divisions_set)

            # Ambil Total Departemen
            cursor.execute("SELECT DISTINCT name FROM departments") # Ambil dari tabel departments
            departments_set = {row['name'].strip() for row in cursor.fetchall()}
            total_departments_count = len(departments_set)

            # (Opsional) Ambil Karyawan Site Bentawak
            cursor.execute("SELECT COUNT(id) AS total FROM employees WHERE LOWER(placement_city) = 'site bentawak'")
            site_bentawak_count = cursor.fetchone()['total']


            current_month_num = datetime.now().month
            current_year = datetime.now().year

            # Karyawan Berulang Tahun Bulan Ini
            cursor.execute("SELECT name, birth_date FROM employees WHERE MONTH(birth_date) = %s", (current_month_num,))
            raw_birthdays = cursor.fetchall()
            for person in raw_birthdays:
                if person['birth_date']:
                    birthdays_this_month.append({
                        'name': person['name'],
                        'birth_date_display': person['birth_date'].strftime('%d %B')
                    })

            # Ambil pengumuman terbaru
            cursor.execute("SELECT id, title, content, source, file_name, file_url, created_by_name, created_at, category, start_date, end_date FROM announcements ORDER BY created_at DESC LIMIT 5")
            latest_announcements_raw = cursor.fetchall()
            for ann in latest_announcements_raw:
                if isinstance(ann['created_at'], datetime):
                    ann['created_at_formatted'] = ann['created_at'].strftime('%d %b %Y %H:%M')
                else:
                    try:
                        ann_datetime = datetime.strptime(str(ann['created_at']), '%Y-%m-%d %H:%M:%S')
                        ann['created_at_formatted'] = ann_datetime.strftime('%d %B %Y %H:%M')
                    except ValueError:
                        ann['created_at_formatted'] = str(ann['created_at'])

                ann['file_type'] = 'image' if ann['file_name'] and is_image_file(ann['file_name']) else 'other'
                latest_announcements.append(ann)


            # Query Cuti Tahunan (untuk semua karyawan yang cuti bulan ini)
            query_annual_leaves = """
                SELECT employee_name, leave_days, start_date, end_date, hrd_status
                FROM leave_applications
                WHERE leave_type = 'Cuti Tahunan'
                AND hrd_status = 'confirmed'
                AND (
                    (YEAR(start_date) = %s AND MONTH(start_date) = %s) OR
                    (YEAR(end_date) = %s AND MONTH(end_date) = %s) OR
                    (start_date < %s AND end_date > %s)
                )
                ORDER BY start_date ASC
            """
            first_day_of_month = date(current_year, current_month_num, 1)
            last_day_of_month = date(current_year, current_month_num % 12 + 1, 1) - timedelta(days=1) # Corrected last_day_of_month calculation

            cursor.execute(query_annual_leaves, (current_year, current_month_num,
                                            current_year, current_month_num,
                                            first_day_of_month, last_day_of_month))
            raw_annual_leaves = cursor.fetchall()

            for leave in raw_annual_leaves:
                current_month_annual_leaves.append({
                    'employee_name': leave['employee_name'],
                    'leave_days': leave['leave_days'],
                    'start_date': leave['start_date'].strftime('%d %b %Y'),
                    'end_date': leave['end_date'].strftime('%d %b %Y'),
                    'hrd_status': leave['hrd_status']
                })
            current_month_annual_leaves.sort(key=lambda x: datetime.strptime(x['start_date'], '%d %b %Y'))

            # Query Cuti Roster (untuk semua karyawan yang cuti bulan ini)
            query_roster_leaves = """
                SELECT employee_name, leave_days, start_date, end_date, hrd_status
                FROM leave_applications
                WHERE leave_type = 'Cuti Roster'
                AND hrd_status = 'confirmed'
                AND (
                    (YEAR(start_date) = %s AND MONTH(start_date) = %s) OR
                    (YEAR(end_date) = %s AND MONTH(end_date) = %s) OR
                    (start_date < %s AND end_date > %s)
                )
                ORDER BY start_date ASC
            """
            cursor.execute(query_roster_leaves, (current_year, current_month_num,
                                            current_year, current_month_num,
                                            first_day_of_month, last_day_of_month))
            raw_roster_leaves = cursor.fetchall()

            for leave in raw_roster_leaves:
                current_month_roster_leaves.append({
                    'employee_name': leave['employee_name'],
                    'leave_days': leave['leave_days'],
                    'start_date': leave['start_date'].strftime('%d %b %Y'),
                    'end_date': leave['end_date'].strftime('%d %b %Y'),
                    'hrd_status': leave['hrd_status']
                })
            current_month_roster_leaves.sort(key=lambda x: datetime.strptime(x['start_date'], '%d %b %Y'))


            # Data khusus untuk Karyawan Dashboard (Saldo Cuti & Pengajuan Menunggu)
            if current_user_role == 'karyawan':
                user_id = g.user['id']

                # Ambil employee_id dari user yang login
                cursor.execute("SELECT employee_id FROM users WHERE id = %s", (user_id,))
                user_employee_id_result = cursor.fetchone()
                employee_id_for_user = user_employee_id_result['employee_id'] if user_employee_id_result else None

                if employee_id_for_user:
                    # Ambil saldo cuti dari tabel employees
                    cursor.execute("SELECT annual_leave_balance, roster_leave_balance FROM employees WHERE id = %s", (employee_id_for_user,))
                    employee_leave_balances = cursor.fetchone()
                    if employee_leave_balances:
                        g.user['annual_leave_balance'] = employee_leave_balances.get('annual_leave_balance', 0)
                        g.user['roster_leave_balance'] = employee_leave_balances.get('roster_leave_balance', 0)
                    else:
                        g.user['annual_leave_balance'] = 0
                        g.user['roster_leave_balance'] = 0

                    # Hitung jumlah pengajuan cuti menunggu untuk karyawan ini
                    cursor.execute("SELECT COUNT(*) AS count FROM leave_applications WHERE employee_id = %s AND hrd_status = 'pending'", (employee_id_for_user,))
                    pending_count_result = cursor.fetchone()
                    pending_leave_applications_count = pending_count_result['count'] if pending_count_result else 0
                    g.user['pending_leave_applications_count'] = pending_leave_applications_count
                else:
                    # Jika user tidak terhubung ke employee, set saldo dan pengajuan ke 0
                    g.user['annual_leave_balance'] = 0
                    g.user['roster_leave_balance'] = 0
                    g.user['pending_leave_applications_count'] = 0


            # --- Bagian untuk Data Kalender (FullCalendar Format) ---
            # 1. Ulang Tahun
            cursor.execute("SELECT name, birth_date FROM employees WHERE birth_date IS NOT NULL")
            birthdays = cursor.fetchall()
            current_year_cal = date.today().year
            for b in birthdays:
                if b['birth_date']: # Ensure birth_date is not None
                    event_date = b['birth_date'].replace(year=current_year_cal)
                    fullcalendar_events.append({
                        'title': f"Ulang Tahun {b['name']}",
                        'start': event_date.isoformat(),
                        'allDay': True,
                        'extendedProps': {'category': 'Ulang Tahun'}
                    })

            # 2. Libur Perusahaan (dari tabel `company_holidays` yang sudah ada)
            cursor.execute("SELECT holiday_date, holiday_name FROM company_holidays")
            holidays_data = cursor.fetchall()
            for h in holidays_data:
                if h['holiday_date']: # Ensure holiday_date is not None
                    fullcalendar_events.append({
                        'title': h['holiday_name'],
                        'start': h['holiday_date'].isoformat(),
                        'allDay': True,
                        'extendedProps': {'category': 'Libur Nasional'}
                    })

            # 3. Pengajuan Cuti/Izin/SPPD/Lembur (Hanya yang Dikonfirmasi/Disetujui HRD)
            # Query untuk Cuti
            query_confirmed_leaves_cal = """
                SELECT la.employee_name, la.leave_type, la.start_date, la.end_date
                FROM leave_applications la
                WHERE la.hrd_status = 'confirmed'
            """
            cursor.execute(query_confirmed_leaves_cal)
            confirmed_leaves_cal = cursor.fetchall()
            for leave in confirmed_leaves_cal:
                if leave['start_date'] and leave['end_date']: # Ensure dates are not None
                    fullcalendar_events.append({
                        'title': f"Cuti {leave['employee_name']} ({leave['leave_type']})",
                        'start': leave['start_date'].isoformat(),
                        'end': (leave['end_date'] + timedelta(days=1)).isoformat(), # FullCalendar end date is exclusive
                        'allDay': True,
                        'extendedProps': {'category': 'Cuti'}
                    })

            # Query untuk Izin
            query_confirmed_izin_cal = """
                SELECT ia.employee_name, ia.izin_type, ia.start_date, ia.end_date
                FROM izin_applications ia
                WHERE ia.hrd_status = 'confirmed'
            """
            cursor.execute(query_confirmed_izin_cal)
            confirmed_izin_cal = cursor.fetchall()
            for izin in confirmed_izin_cal:
                if izin['start_date'] and izin['end_date']: # Ensure dates are not None
                    fullcalendar_events.append({
                        'title': f"Izin {izin['employee_name']} ({izin['izin_type']})",
                        'start': izin['start_date'].isoformat(),
                        'end': (izin['end_date'] + timedelta(days=1)).isoformat(),
                        'allDay': True,
                        'extendedProps': {'category': 'Izin'}
                    })

            # Query untuk SPPD
            query_confirmed_sppd_cal = """
                SELECT sa.employee_name, sa.destination, sa.start_date, sa.end_date
                FROM sppd_applications sa
                WHERE sa.hrd_status = 'confirmed'
            """
            cursor.execute(query_confirmed_sppd_cal)
            confirmed_sppd_cal = cursor.fetchall()
            for sppd in confirmed_sppd_cal:
                if sppd['start_date'] and sppd['end_date']: # Ensure dates are not None
                    fullcalendar_events.append({
                        'title': f"SPPD {sppd['employee_name']} ({sppd['destination']})",
                        'start': sppd['start_date'].isoformat(),
                        'end': (sppd['end_date'] + timedelta(days=1)).isoformat(),
                        'allDay': True,
                        'extendedProps': {'category': 'SPPD'}
                    })

            # Query untuk Lembur
            query_confirmed_lembur_cal = """
                SELECT la.employee_name, la.date, la.start_time, la.end_time, la.task_description
                FROM lembur_applications la
                WHERE la.hrd_status = 'confirmed'
            """
            cursor.execute(query_confirmed_lembur_cal)
            confirmed_lembur_cal = cursor.fetchall()
            for lembur in confirmed_lembur_cal:
                if lembur['date'] and lembur['start_time'] and lembur['end_time']: # Ensure all time components are not None
                    lembur_start_datetime = datetime.combine(lembur['date'], lembur['start_time'])
                    lembur_end_datetime = datetime.combine(lembur['date'], lembur['end_time'])
                    fullcalendar_events.append({
                        'title': f"Lembur {lembur['employee_name']}",
                        'start': lembur_start_datetime.isoformat(),
                        'end': lembur_end_datetime.isoformat(),
                        'allDay': False,
                        'extendedProps': {'category': 'Lembur', 'task': lembur['task_description']}
                    })

            # Query untuk Pengumuman yang memiliki tanggal (Cuti Bersama, dll)
            cursor.execute("SELECT id, title, content, start_date, end_date, category FROM announcements WHERE start_date IS NOT NULL AND category IN ('Cuti Bersama', 'Libur Nasional', 'Acara Perusahaan', 'Pengumuman')")
            announcements_events = cursor.fetchall()
            for ann_event in announcements_events:
                if ann_event['start_date']: # Ensure start_date is not None
                    event_end = (ann_event['end_date'] + timedelta(days=1)).isoformat() if ann_event['end_date'] else ann_event['start_date'].isoformat()
                    fullcalendar_events.append({
                        'title': ann_event['title'],
                        'start': ann_event['start_date'].isoformat(),
                        'end': event_end,
                        'allDay': True,
                        'extendedProps': {
                            'category': ann_event['category'],
                            'content': ann_event['content'],
                            'id': ann_event['id']
                        }
                    })


        except Error as e:
            print(f"ERROR render_dashboard_content: Error fetching data from MySQL: {e}")
            flash(f"Gagal memuat data dashboard: {e}", "danger")
        finally:
            if conn:
                conn.close()

    print(f"DEBUG: Merender template {current_user_role}/dashboard.html")
    return render_template(f'{current_user_role}/dashboard.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           total_employees_count=total_employees_count,
                           site_bentawak_count=site_bentawak_count,
                           total_divisions_count=total_divisions_count,
                           total_departments_count=total_departments_count,
                           birthdays_this_month=birthdays_this_month,
                           latest_announcements=latest_announcements,
                           current_month_annual_leaves=current_month_annual_leaves,
                           current_month_roster_leaves=current_month_roster_leaves,
                           events=json.dumps(fullcalendar_events),
                           current_year=current_year,
                           css_version=css_version,
                           now=datetime.now())

    # --- HAPUS BLOK KODE DI BAWAH INI ---
    # conn = get_mysql_connection()
    # if not conn:
    #     flash('Koneksi database gagal.', 'danger')
    #     # Jika koneksi gagal, pastikan semua variabel tetap diinisialisasi
    #     return render_template(f'{current_user_role}/employees_list.html',
    #                            user=current_user_data,
    #                            current_user_display_name=current_user_display_name,
    #                            current_user_display_jabatan=current_user_display_jabatan,
    #                            employees=employees_data, # Sudah kosong
    #                            total_employees_filtered=total_employees_filtered, # Sudah nol
    #                            search_query=search_query,
    #                            filter_division_id=filter_division_id,
    #                            filter_department_id=filter_department_id,
    #                            filter_employment_type=filter_employment_type,
    #                            filter_gender=filter_gender,
    #                            divisions_for_filter=divisions_for_filter, # Sudah kosong
    #                            departments_for_filter=departments_for_filter, # Sudah kosong
    #                            employees_for_manager_dropdown=employees_for_manager_dropdown, # Pastikan ini
    #                            unique_employee_types=unique_employee_types, # Pastikan ini
    #                            month_names=month_names, # Pastikan ini
    #                            css_version=css_version,
    #                            now=datetime.now())

    # try:
    #     cursor = conn.cursor(dictionary=True)

    #     # Base query untuk karyawan
    #     query = """
    #         SELECT
    #             e.*,
    #             d.name AS division_name,
    #             dept.name AS department_name,
    #             m.name AS manager_name
    #         FROM employees e
    #         LEFT JOIN divisions d ON e.division_id = d.id
    #         LEFT JOIN departments dept ON e.department_id = dept.id
    #         LEFT JOIN employees m ON e.manager_id = m.id
    #         WHERE 1=1
    #     """
    #     params = []

    #     # Add search filters (kode ini sudah ada dan terlihat benar)
    #     if search_query:
    #         query += " AND (e.name LIKE %s OR e.nik LIKE %s OR e.jabatan LIKE %s OR d.name LIKE %s OR dept.name LIKE %s)"
    #         search_param = f"%{search_query}%"
    #         params.extend([search_param, search_param, search_param, search_param, search_param])
    #     if filter_division_id:
    #         query += " AND e.division_id = %s"
    #         params.append(filter_division_id)
    #     if filter_department_id:
    #         query += " AND e.department_id = %s"
    #         params.append(filter_department_id)
    #     if filter_employment_type:
    #         query += " AND e.employment_type = %s"
    #         params.append(filter_employment_type)
    #     if filter_gender:
    #         query += " AND e.gender = %s"
    #         params.append(filter_gender)

    #     query += " ORDER BY e.name ASC"

    #     cursor.execute(query, tuple(params))
    #     raw_employees = cursor.fetchall()

    #     for employee in raw_employees:
    #         # Format tanggal (ini sudah benar)
    #         employee['hire_date_formatted'] = employee['hire_date'].strftime('%d %b %Y') if employee['hire_date'] else 'N/A'
    #         employee['birth_date_formatted'] = employee['birth_date'].strftime('%d %b %Y') if employee['birth_date'] else 'N/A'
    #         employee['contract_start_date_formatted'] = employee['contract_start_date'].strftime('%d %b %Y') if employee['contract_start_date'] else 'N/A'
    #         employee['contract_end_date_formatted'] = employee['contract_end_date'].strftime('%d %b %Y') if employee['contract_end_date'] else 'N/A'

    #         # Dapatkan URL foto profil yang benar (ini juga sudah benar)
    #         employee['profile_picture_url'] = get_profile_picture_url(employee.get('profile_pic_url'), employee.get('gender'))

    #         employees_data.append(employee)

    #     total_employees_filtered = len(employees_data)

    #     # Ambil data untuk dropdown filter (ini juga sudah benar)
    #     divisions_for_filter = get_all_divisions()
    #     departments_for_filter = get_all_departments()

    #     # Tambahkan pengambilan data untuk dropdown lain jika digunakan di template employees_list.html
    #     # Misalnya untuk filter tipe karyawan atau manajer
    #     cursor.execute("SELECT DISTINCT employment_type FROM employees WHERE employment_type IS NOT NULL ORDER BY employment_type ASC")
    #     unique_employee_types = [row['employment_type'] for row in cursor.fetchall()]

    #     # Contoh: Jika ada filter bulan lahir
    #     month_names = [
    #         {'value': 1, 'name': 'Januari'}, {'value': 2, 'name': 'Februari'}, {'value': 3, 'name': 'Maret'},
    #         {'value': 4, 'name': 'April'}, {'value': 5, 'name': 'Mei'}, {'value': 6, 'name': 'Juni'},
    #         {'value': 7, 'name': 'Juli'}, {'value': 8, 'name': 'Agustus'}, {'value': 9, 'name': 'September'},
    #         {'value': 10, 'name': 'Oktober'}, {'value': 11, 'name': 'November'}, {'value': 12, 'name': 'Desember'}
    #     ]


    # except Error as e:
    #     print(f"ERROR employees_list: Gagal mengambil data karyawan dari MySQL: {e}")
    #     flash(f"Gagal memuat data karyawan: {e}", "danger")
    #     # Variabel-variabel akan tetap pada nilai inisialisasi kosong
    # finally:
    #     if conn:
    #         conn.close()

    # return render_template(f'{current_user_role}/employees_list.html',
    #                        user=current_user_data,
    #                        current_user_display_name=current_user_display_name,
    #                        current_user_display_jabatan=current_user_display_jabatan,
    #                        employees=employees_data,
    #                        total_employees_filtered=total_employees_filtered,
    #                        search_query=search_query,
    #                        filter_division_id=filter_division_id,
    #                        filter_department_id=filter_department_id,
    #                        filter_employment_type=filter_employment_type,
    #                        filter_gender=filter_gender,
    #                        divisions_for_filter=divisions_for_filter,
    #                        departments_for_filter=departments_for_filter,
    #                        employees_for_manager_dropdown=employees_for_manager_dropdown, # Pastikan ini diteruskan
    #                        unique_employee_types=unique_employee_types, # Pastikan ini diteruskan
    #                        month_names=month_names, # Pastikan ini diteruskan
    #                        css_version=css_version,
    #                        now=datetime.now())
    # --- AKHIR BLOK KODE YANG HARUS DIHAPUS ---

@app.route('/employee/<uuid:id>') # Pastikan ini menggunakan <uuid:id>
@login_required
def employee_detail(id):
    conn = get_mysql_connection()
    employee_data = None
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('employees_list'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT e.*, e.profile_pic_url, dept.name AS department_name_from_table, d.name AS division_name_from_table
            FROM employees e
            LEFT JOIN departments dept ON e.department_id = dept.id
            LEFT JOIN divisions d ON dept.division_id = d.id
            WHERE e.id = %s
        """, (str(id),)) # Pastikan id diubah ke string saat digunakan di SQL
        employee_data = cursor.fetchone()

        if not employee_data:
            flash('Karyawan tidak ditemukan.', 'danger')
            return redirect(url_for('employees_list'))

        # Hitung masa_kerja
        if employee_data.get('hire_date'):
            try:
                hire_date_obj = employee_data['hire_date']
                today = date.today()
                delta = today - hire_date_obj
                years = delta.days // 365
                remaining_days = delta.days % 365
                months = (remaining_days // 30) % 12
                employee_data['masa_kerja'] = f"{years} tahun {months} bulan"
            except Exception as e:
                print(f"Error calculating masa_kerja for {employee_data.get('name')}: {e}")
                employee_data['masa_kerja'] = "N/A"
        else:
            employee_data['masa_kerja'] = "N/A"

        # Hitung umur
        if employee_data.get('birth_date'):
            try:
                birth_date_obj = employee_data['birth_date']
                today = date.today()
                age = today.year - birth_date_obj.year - ((today.month, today.day) < (birth_date_obj.month, birth_date_obj.day))
                employee_data['umur'] = f"{age} tahun"
            except Exception as e:
                print(f"Error calculating umur for {employee_data.get('name')}: {e}")
                employee_data['umur'] = "N/A"
        else:
            employee_data['umur'] = "N/A"

        # Periksa apakah karyawan memiliki akun pengguna
        cursor.execute("SELECT id, status, role, username FROM users WHERE employee_id = %s LIMIT 1", (employee_data['id'],))
        user_account_data = cursor.fetchone()
        if user_account_data:
            employee_data['has_user_account'] = True
            employee_data['user_account_id'] = user_account_data['id']
            employee_data['user_account_status'] = user_account_data.get('status', 'unknown')
            employee_data['user_account_role'] = user_account_data.get('role', 'unknown')
            employee_data['user_account_username'] = user_account_data.get('username', 'N/A')
        else:
            employee_data['has_user_account'] = False
            employee_data['user_account_id'] = None
            employee_data['user_account_status'] = 'N/A'
            employee_data['user_account_role'] = 'N/A'
            employee_data['user_account_username'] = 'N/A'

        # Dapatkan Nama Manajer
        if employee_data.get('manager_id'):
            cursor.execute("SELECT name FROM employees WHERE id = %s LIMIT 1", (employee_data['manager_id'],))
            manager_employee_info = cursor.fetchone()
            employee_data['manager_name'] = manager_employee_info['name'] if manager_employee_info else 'Manajer Tidak Ditemukan'
        else:
            employee_data['manager_name'] = 'Belum Ditentukan'

        # Gunakan nama divisi dan departemen dari tabel divisions/departments
        employee_data['division'] = employee_data['division_name_from_table'] if employee_data['division_name_from_table'] else 'N/A'
        employee_data['department'] = employee_data['department_name_from_table'] if employee_data['department_name_from_table'] else 'N/A'

        # Dapatkan URL foto profil yang benar
        employee_data['profile_picture_url'] = get_profile_picture_url(employee_data.get('profile_pic_url'), employee_data.get('gender'))

        # Hitung informasi cuti roster
        roster_info = calculate_roster_leave_info(
            employee_data.get('hire_date'),
            employee_data.get('jabatan'),
            employee_data.get('golongan')
        )
        employee_data['roster_leave_info'] = roster_info

        # Annual Leave Info (jatah cuti tahunan default 12 hari)
        employee_data['annual_leave_entitlement'] = 12 # Jatah cuti tahunan

    except Error as e:
        print(f"ERROR employee_detail: {e}")
        flash(f"Gagal memuat detail karyawan: {e}", "danger")
        return redirect(url_for('employees_list'))
    finally:
        if conn:
            conn.close()

    return render_template(f'{g.user["role"]}/employee_detail.html',
                           employee=employee_data,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

# ------------------------------------------------------------------------------------------------- #
# --- Rute Daftar Karyawan ---
# ------------------------------------------------------------------------------------------------- #
@app.route('/employees_list')
@login_required
def employees_list():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data['role']

    search_query = request.args.get('search', '').strip()
    filter_placement_city = request.args.get('filter_placement_city', '').strip()
    filter_gender = request.args.get('filter_gender', '').strip()
    filter_employment_type = request.args.get('filter_employment_type', '').strip()
    filter_department = request.args.get('filter_department', '').strip()
    filter_division = request.args.get('filter_division', '').strip()
    filter_month = request.args.get('filter_month', '').strip()

    employees = []
    total_employees_filtered = 0
    unique_placement_cities = set()
    unique_employee_types = set()
    unique_departments = set()
    unique_divisions = set()

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template(f'{current_user_role}/employees_list.html',
                               user=current_user_data,
                               current_user_display_name=current_user_display_name,
                               current_user_display_jabatan=current_user_display_jabatan,
                               employees=employees,
                               total_employees_filtered=total_employees_filtered,
                               search_query=search_query,
                               filter_placement_city=filter_placement_city,
                               filter_gender=filter_gender,
                               filter_employment_type=filter_employment_type,
                               filter_department=filter_department,
                               filter_division=filter_division,
                               filter_month=filter_month,
                               unique_placement_cities=sorted(list(unique_placement_cities)),
                               unique_employee_types=sorted(list(unique_employee_types)),
                               unique_departments=sorted(list(unique_departments)),
                               unique_divisions=sorted(list(unique_divisions)),
                               divisions_for_dropdown=get_all_divisions(),
                               departments_for_dropdown=get_all_departments(),
                               css_version=css_version,
                               month_names=get_month_names(),
                               now=datetime.now())

    try:
        cursor = conn.cursor(dictionary=True)

        # Query untuk mengambil semua data yang dibutuhkan untuk filter dan tampilan
        # Pastikan hire_date diambil di sini
        query = """
            SELECT
                e.id, e.nik, e.name, e.gender, e.jabatan, e.golongan, e.placement_city,
                e.employment_type, e.phone, e.email, e.address, e.origin_city,
                e.birth_place, e.birth_date, e.religion, e.citizenship, e.marital_status,
                e.pph_status, e.blood_type, e.bpjs_kes_no, e.bpjs_tk_no, e.bpjs_pen_no,
                e.education_level, e.education_major, e.training_history, e.certifications,
                e.id_card_no, e.family_card_no, e.npwp_no, e.emergency_contact,
                e.annual_leave_balance, e.roster_leave_balance, e.profile_pic_url,
                e.hire_date, # Pastikan hire_date diambil
                m.name AS manager_name,
                u.id AS user_account_id, u.username AS user_account_username, u.status AS user_account_status, u.role AS user_account_role,
                d.name AS division_name, dept.name AS department_name
            FROM employees e
            LEFT JOIN employees m ON e.manager_id = m.id
            LEFT JOIN users u ON e.id = u.employee_id
            LEFT JOIN divisions d ON e.division_id = d.id
            LEFT JOIN departments dept ON e.department_id = dept.id
            WHERE 1=1
        """
        params = []

        if search_query:
            query += " AND (e.nik LIKE %s OR e.name LIKE %s OR e.jabatan LIKE %s)"
            params.extend([f"%{search_query}%", f"%{search_query}%", f"%{search_query}%"])
        if filter_placement_city:
            query += " AND e.placement_city = %s"
            params.append(filter_placement_city)
        if filter_gender:
            query += " AND e.gender = %s"
            params.append(filter_gender)
        if filter_employment_type:
            query += " AND e.employment_type = %s"
            params.append(filter_employment_type)
        if filter_department:
            query += " AND dept.name = %s"
            params.append(filter_department)
        if filter_division:
            query += " AND d.name = %s"
            params.append(filter_division)
        if filter_month:
            query += " AND MONTH(e.birth_date) = %s"
            params.append(filter_month)

        query += " ORDER BY e.name ASC"

        cursor.execute(query, tuple(params))
        employees = cursor.fetchall()

        total_employees_filtered = len(employees)

        # Proses data untuk tampilan dan dropdown filter
        for employee in employees:
            # Format tanggal lahir
            employee['birth_date_formatted'] = employee['birth_date'].strftime('%d %b %Y') if employee['birth_date'] else 'N/A'

            # NEW: Format tanggal gabung
            employee['hire_date_formatted'] = employee['hire_date'].strftime('%d %b %Y') if employee['hire_date'] else 'N/A'

            # Hitung masa_kerja
            if employee.get('hire_date'):
                try:
                    hire_date_obj = employee['hire_date']
                    today = date.today()
                    delta = today - hire_date_obj
                    years = delta.days // 365
                    remaining_days = delta.days % 365
                    months = (remaining_days // 30) % 12
                    employee['masa_kerja'] = f"{years} tahun {months} bulan"
                except Exception as e:
                    print(f"Error calculating masa_kerja for {employee.get('name')}: {e}")
                    employee['masa_kerja'] = "N/A"
            else:
                employee['masa_kerja'] = "N/A"

            # Hitung umur
            if employee.get('birth_date'):
                try:
                    birth_date_obj = employee['birth_date']
                    today = date.today()
                    age = today.year - birth_date_obj.year - ((today.month, today.day) < (birth_date_obj.month, birth_date_obj.day))
                    employee['umur'] = f"{age} tahun"
                except Exception as e:
                    print(f"Error calculating umur for {employee.get('name')}: {e}")
                    employee['umur'] = "N/A"
            else:
                employee['umur'] = "N/A"

            # Dapatkan URL foto profil yang benar
            employee['profile_picture_url'] = get_profile_picture_url(employee.get('profile_pic_url'), employee.get('gender'))

            # Tentukan apakah memiliki akun pengguna
            employee['has_user_account'] = employee['user_account_id'] is not None

            # Kumpulkan nilai unik untuk filter dropdown
            if employee['placement_city']:
                unique_placement_cities.add(employee['placement_city'])
            if employee['employment_type']:
                unique_employee_types.add(employee['employment_type'])
            if employee['department_name']:
                unique_departments.add(employee['department_name'])
            if employee['division_name']:
                unique_divisions.add(employee['division_name'])

    except Error as e:
        print(f"ERROR employees_list: {e}")
        flash(f"Gagal memuat data karyawan: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/employees_list.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           employees=employees,
                           total_employees_filtered=total_employees_filtered,
                           search_query=search_query,
                           filter_placement_city=filter_placement_city,
                           filter_gender=filter_gender,
                           filter_employment_type=filter_employment_type,
                           filter_department=filter_department,
                           filter_division=filter_division,
                           filter_month=filter_month,
                           unique_placement_cities=sorted(list(unique_placement_cities)),
                           unique_employee_types=sorted(list(unique_employee_types)),
                           unique_departments=sorted(list(unique_departments)),
                           unique_divisions=sorted(list(unique_divisions)),
                           divisions_for_dropdown=get_all_divisions(),
                           departments_for_dropdown=get_all_departments(),
                           css_version=css_version,
                           month_names=get_month_names(),
                           now=datetime.now())

# Rute untuk menampilkan dan memproses form tambah karyawan
@app.route('/add_employee', methods=['GET'])
@login_required
@role_required(['admin', 'hrd'])
def add_employee():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    divisions_for_dropdown = get_all_divisions()
    departments_for_dropdown = get_all_departments()
    # KOREKSI: Gunakan fungsi yang benar untuk mendapatkan daftar manajer
    employees_for_manager_dropdown = get_employees_eligible_as_managers() # NAMA FUNGSI DIUBAH DI SINI

    return render_template(f'{current_user_role}/add_employee_form_partial.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           employee=None, # Untuk mode tambah, employee adalah None
                           divisions_for_dropdown=divisions_for_dropdown,
                           departments_for_dropdown=departments_for_dropdown,
                           employees_for_manager_dropdown=employees_for_manager_dropdown,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/add_employee_post', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def add_employee_post():
    if request.method == 'POST':
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('employees_list'))

        try:
            cursor = conn.cursor()
            employee_id = str(uuid.uuid4())

            # Ambil data dari form
            nik = request.form['nik']
            name = request.form['name']
            gender = request.form['gender']
            birth_place = request.form.get('birth_place', '')
            birth_date_str = request.form.get('birth_date', '')
            religion = request.form.get('religion', '')
            citizenship = request.form.get('citizenship', '')
            marital_status = request.form.get('marital_status', '')
            blood_type = request.form.get('blood_type', '')

            hire_date_str = request.form['hire_date']
            jabatan = request.form['jabatan']
            level = request.form.get('level', '')
            golongan = request.form.get('golongan', '')
            # Ambil division_id dan department_id dari form
            division_id = request.form.get('division_id')
            department_id = request.form.get('department_id')
            job_description = request.form.get('job_description', '')
            employment_type = request.form.get('employment_type', '')
            manager_id = request.form.get('manager_id')
            if manager_id == '': manager_id = None # Set to None if empty string

            email = request.form.get('email', '')
            phone = request.form.get('phone', '')
            address = request.form.get('address', '')
            placement_city = request.form.get('placement_city', '')
            origin_city = request.form.get('origin_city', '')
            emergency_contact = request.form.get('emergency_contact', '')

            education_level = request.form.get('education_level', '')
            education_major = request.form.get('education_major', '')
            training_history = request.form.get('training_history', '')
            certifications = request.form.get('certifications', '')

            bpjs_kes_no = request.form.get('bpjs_kes_no', '')
            bpjs_tk_no = request.form.get('bpjs_tk_no', '')
            bpjs_pen_no = request.form.get('bpjs_pen_no', '')

            id_card_no = request.form.get('id_card_no', '')
            family_card_no = request.form.get('family_card_no', '')
            npwp_no = request.form.get('npwp_no', '')
            pph_status = request.form.get('pph_status', '')

            annual_leave_balance = 12 # Default 12 hari untuk semua karyawan baru
            # roster_leave_balance tidak lagi diambil dari form sebagai saldo,
            # karena jatahnya akan dihitung dinamis. Anda bisa menghapusnya atau membiarkannya 0.
            roster_leave_balance = 0 # Inisialisasi default

            contract_start_date_str = request.form.get('contract_start_date', '')
            contract_end_date_str = request.form.get('contract_end_date', '')
            contract_duration_months = request.form.get('contract_duration_months', 0)
            contract_renewal_count = request.form.get('contract_renewal_count', 0)

            profile_pic_file = request.files.get('profile_pic')
            profile_pic_filename = None

            # Konversi tanggal
            birth_date = datetime.strptime(birth_date_str, '%Y-%m-%d').date() if birth_date_str else None
            hire_date = datetime.strptime(hire_date_str, '%Y-%m-%d').date() if hire_date_str else None
            contract_start_date = datetime.strptime(contract_start_date_str, '%Y-%m-%d').date() if contract_start_date_str else None
            contract_end_date = datetime.strptime(contract_end_date_str, '%Y-%m-%d').date() if contract_end_date_str else None

            # Handle file upload
            if profile_pic_file and profile_pic_file.filename:
                filename = secure_filename(profile_pic_file.filename)
                unique_filename = str(uuid.uuid4()) + '_' + filename
                file_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], unique_filename)
                profile_pic_file.save(file_path)
                profile_pic_filename = unique_filename
            else:
                profile_pic_filename = None # Pastikan ini None jika tidak ada file diunggah

            # Masukkan data ke database
            insert_query = """
                INSERT INTO employees (
                    id, nik, name, gender, birth_place, birth_date, religion, citizenship, marital_status, blood_type,
                    hire_date, jabatan, level, golongan, division_id, department_id, job_description, employment_type, manager_id,
                    email, phone, address, placement_city, origin_city, emergency_contact,
                    education_level, education_major, training_history, certifications,
                    bpjs_kes_no, bpjs_tk_no, bpjs_pen_no,
                    id_card_no, family_card_no, npwp_no, pph_status,
                    annual_leave_balance, roster_leave_balance, profile_pic_url, created_at, updated_at,
                    contract_start_date, contract_end_date, contract_duration_months, contract_renewal_count
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s,
                          %s, %s, %s,
                          %s, %s, %s, %s,
                          %s, %s, %s, NOW(), NOW(),
                          %s, %s, %s, %s)
            """
            cursor.execute(insert_query, (
                employee_id, nik, name, gender, birth_place, birth_date, religion, citizenship, marital_status, blood_type,
                hire_date, jabatan, level, golongan, division_id, department_id, job_description, employment_type, manager_id,
                email, phone, address, placement_city, origin_city, emergency_contact,
                education_level, education_major, training_history, certifications,
                bpjs_kes_no, bpjs_tk_no, bpjs_pen_no,
                id_card_no, family_card_no, npwp_no, pph_status,
                annual_leave_balance, roster_leave_balance, profile_pic_filename, # annual_leave_balance dan roster_leave_balance
                contract_start_date, contract_end_date, contract_duration_months, contract_renewal_count
            ))
            conn.commit()
            flash('Karyawan baru berhasil ditambahkan!', 'success')
            return redirect(url_for('employees_list'))

        except Error as e:
            conn.rollback()
            print(f"ERROR add_employee_post: Gagal menambahkan karyawan: {e}")
            flash(f"Gagal menambahkan karyawan: {e}", "danger")
        finally:
            if conn:
                conn.close()
    return redirect(url_for('employees_list')) # Fallback jika bukan POST request

# Rute Edit Karyawan (GET dan POST)
@app.route('/edit_employee/<uuid:id>', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def edit_employee(id): # ID karyawan di sini adalah objek UUID
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    employee = None
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('employees_list'))

    divisions_for_dropdown = get_all_divisions()
    departments_for_dropdown = get_all_departments()
    # KOREKSI: Gunakan fungsi yang benar untuk mendapatkan daftar manajer
    employees_for_manager_dropdown = get_employees_eligible_as_managers() # NAMA FUNGSI DIUBAH DI SINI

    if request.method == 'GET':
        try:
            cursor = conn.cursor(dictionary=True)
            # Ambil semua kolom, termasuk division_id dan department_id
            cursor.execute("""
                SELECT
                    e.*,
                    d.name AS division_name_from_table,
                    dept.name AS department_name_from_table
                FROM employees e
                LEFT JOIN divisions d ON e.division_id = d.id
                LEFT JOIN departments dept ON e.department_id = dept.id
                WHERE e.id = %s
            """, (str(id),)) # KOREKSI: Konversi UUID ke string di sini
            employee = cursor.fetchone()

            if employee:
                # Format tanggal untuk input type="date"
                employee['hire_date'] = employee['hire_date'].strftime('%Y-%m-%d') if employee['hire_date'] else ''
                employee['birth_date'] = employee['birth_date'].strftime('%Y-%m-%d') if employee['birth_date'] else ''
                employee['contract_start_date'] = employee['contract_start_date'].strftime('%Y-%m-%d') if employee['contract_start_date'] else ''
                employee['contract_end_date'] = employee['contract_end_date'].strftime('%Y-%m-%d') if employee['contract_end_date'] else ''

                # Dapatkan URL foto profil yang benar
                employee['profile_picture_url'] = get_profile_picture_url(employee.get('profile_pic_url'), employee.get('gender'))

            else:
                flash('Karyawan tidak ditemukan.', 'danger')
                return redirect(url_for('employees_list'))

        except Error as e:
            print(f"ERROR edit_employee (GET): Gagal mengambil data karyawan: {e}")
            flash(f"Gagal memuat data karyawan: {e}", "danger")
            return redirect(url_for('employees_list'))
        finally:
            conn.close()

        return render_template(f'{current_user_role}/add_employee_form_partial.html',
                               user=current_user_data,
                               current_user_display_name=current_user_display_name,
                               current_user_display_jabatan=current_user_display_jabatan,
                               employee=employee,
                               divisions_for_dropdown=divisions_for_dropdown,
                               departments_for_dropdown=departments_for_dropdown,
                               employees_for_manager_dropdown=employees_for_manager_dropdown,
                               css_version=css_version,
                               now=datetime.now())

    elif request.method == 'POST':
        try:
            cursor = conn.cursor()
            data = request.form
            file = request.files.get('profile_pic')

            # Ambil path foto profil lama dari database
            cursor.execute("SELECT profile_pic_url, gender FROM employees WHERE id = %s", (str(id),)) # KOREKSI: Konversi UUID ke string di sini
            old_employee_data = cursor.fetchone()
            old_profile_pic_path = old_employee_data[0] if old_employee_data else None
            old_gender = old_employee_data[1] if old_employee_data else None

            profile_picture_filename = old_profile_pic_path # Default ke path lama

            if file and allowed_file(file.filename) and is_image_file(file.filename):
                # Hapus foto lama jika ada
                if old_profile_pic_path and os.path.exists(os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], old_profile_pic_path)):
                    # Extract filename from full URL if it's a URL
                    if old_profile_pic_path.startswith('/static/uploads/profile_pics/'):
                        old_filename_only = old_profile_pic_path.split('/')[-1]
                        full_old_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], old_filename_only)
                        if os.path.exists(full_old_path):
                            os.remove(full_old_path)
                            print(f"DEBUG: Foto lama '{full_old_path}' berhasil dihapus.")
                        else:
                            print(f"WARNING: File foto lama tidak ditemukan di path: {full_old_path}")
                    else: # If it's just a filename
                        full_old_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], old_profile_pic_path)
                        if os.path.exists(full_old_path):
                            os.remove(full_old_path)
                            print(f"DEBUG: Foto lama '{full_old_path}' berhasil dihapus.")
                        else:
                            print(f"WARNING: File foto lama tidak ditemukan di path: {full_old_path}")

                filename = secure_filename(str(uuid.uuid4()) + os.path.splitext(file.filename)[1])
                file.save(os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], filename))
                profile_picture_filename = filename # Simpan hanya nama file

            elif 'clear_profile_pic' in data: # Jika checkbox "Hapus Foto" dicentang
                if old_profile_pic_path:
                    # Extract filename from full URL if it's a URL
                    if old_profile_pic_path.startswith('/static/uploads/profile_pics/'):
                        old_filename_only = old_profile_pic_path.split('/')[-1]
                        full_old_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], old_filename_only)
                        if os.path.exists(full_old_path):
                            os.remove(full_old_path)
                            print(f"DEBUG: Foto lama '{full_old_path}' berhasil dihapus karena clear_profile_pic.")
                        else:
                            print(f"WARNING: File foto lama tidak ditemukan di path: {full_old_path}")
                    else: # If it's just a filename
                        full_old_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], old_profile_pic_path)
                        if os.path.exists(full_old_path):
                            os.remove(full_old_path)
                            print(f"DEBUG: Foto lama '{full_old_path}' berhasil dihapus karena clear_profile_pic.")
                        else:
                            print(f"WARNING: File foto lama tidak ditemukan di path: {full_old_path}")
                profile_picture_filename = None # Set path ke None

            # Convert empty strings to None for date and numeric fields
            birth_date = data.get('birth_date') if data.get('birth_date') else None
            hire_date = data.get('hire_date') if data.get('hire_date') else None
            contract_start_date = data.get('contract_start_date') if data.get('contract_start_date') else None
            contract_end_date = data.get('contract_end_date') if data.get('contract_end_date') else None

            annual_leave_balance = int(data.get('annual_leave_balance', 0))
            roster_leave_balance = int(data.get('roster_leave_balance', 0))
            contract_duration_months = int(data.get('contract_duration_months')) if data.get('contract_duration_months') else None
            contract_renewal_count = int(data.get('contract_renewal_count')) if data.get('contract_renewal_count') else None

            # Pastikan division_id dan department_id di-handle sebagai None jika string kosong
            division_id = data.get('division_id') if data.get('division_id') else None
            department_id = data.get('department_id') if data.get('department_id') else None
            manager_id = data.get('manager_id') if data.get('manager_id') else None


            cursor.execute("""
                UPDATE employees SET
                    nik = %s, name = %s, gender = %s, birth_place = %s, birth_date = %s, religion = %s,
                    citizenship = %s, marital_status = %s, blood_type = %s, email = %s, phone = %s,
                    address = %s, placement_city = %s, origin_city = %s, hire_date = %s, jabatan = %s,
                    level = %s, golongan = %s, job_description = %s, employment_type = %s,
                    annual_leave_balance = %s, roster_leave_balance = %s,
                    emergency_contact = %s,
                    education_level = %s, education_major = %s, training_history = %s, certifications = %s,
                    id_card_no = %s, family_card_no = %s, npwp_no = %s, pph_status = %s,
                    profile_pic_url = %s, manager_id = %s,
                    contract_start_date = %s, contract_end_date = %s, contract_duration_months = %s, contract_renewal_count = %s,
                    division_id = %s, department_id = %s,
                    bpjs_kes_no = %s, bpjs_tk_no = %s, bpjs_pen_no = %s,
                    updated_at = NOW()
                WHERE id = %s
            """, (
                data.get('nik'), data.get('name'), data.get('gender'), data.get('birth_place'), birth_date,
                data.get('religion'), data.get('citizenship'), data.get('marital_status'), data.get('blood_type'),
                data.get('email'), data.get('phone'), data.get('address'), data.get('placement_city'),
                data.get('origin_city'), hire_date, data.get('jabatan'), data.get('level'), data.get('golongan'),
                data.get('job_description'), data.get('employment_type'),
                annual_leave_balance, roster_leave_balance,
                data.get('emergency_contact'),
                data.get('education_level'), data.get('education_major'), data.get('training_history'), data.get('certifications'),
                data.get('id_card_no'), data.get('family_card_no'), data.get('npwp_no'), data.get('pph_status'),
                profile_picture_filename, manager_id,
                contract_start_date, contract_end_date,
                contract_duration_months,
                contract_renewal_count,
                division_id, department_id,
                data.get('bpjs_kes_no'), data.get('bpjs_tk_no'), data.get('bpjs_pen_no'),
                str(id) # KOREKSI: Konversi UUID ke string di sini
            ))
            conn.commit()
            flash('Data karyawan berhasil diperbarui!', 'success')
        except Error as e:
            conn.rollback()
            print(f"ERROR edit_employee (POST): Gagal memperbarui karyawan: {e}")
            flash(f"Gagal memperbarui karyawan: {e}", "danger")
        finally:
            if conn:
                conn.close()
        return redirect(url_for('employees_list'))

@app.route('/get_add_employee_form_content')
@login_required
@role_required(['admin', 'hrd'])
def get_add_employee_form_content():
    conn = get_mysql_connection()
    managers = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Mengambil ID dan Nama dari tabel employees untuk karyawan yang memiliki peran 'manager'
            cursor.execute("""
                SELECT e.id, e.name
                FROM employees e
                JOIN users u ON e.id = u.employee_id
                WHERE u.role = 'manager' AND u.status = 'active'
            """) # Hanya manajer aktif
            raw_managers = cursor.fetchall()
            managers = [{'id': m['id'], 'name': m.get('name', 'Nama Tidak Diketahui')} for m in raw_managers]
            managers.sort(key=lambda x: x['name'].lower())
        except Error as e:
            print(f"ERROR get_add_employee_form_content: {e}")
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/add_employee_form_partial.html', managers=managers, now=datetime.now())

@app.route('/add_employee_submit', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def add_employee_submit():
    conn = get_mysql_connection()
    if not conn:
        return jsonify({'status': 'danger', 'message': 'Koneksi database gagal.'}), 500
    try:
        cursor = conn.cursor(dictionary=True) # Pastikan kursor adalah dictionary=True

        # Ambil dan bersihkan data form
        nik = request.form.get('nik', '').strip()
        name = request.form.get('name', '').strip()
        gender = request.form.get('gender', '').strip()
        hire_date_str = request.form.get('hire_date', '').strip()
        placement_city = request.form.get('placement_city', '').strip()
        employment_type = request.form.get('employment_type', '').strip() # NEW: Ambil employment_type

        # Validasi input wajib
        if not nik or not name or not gender or not hire_date_str or not placement_city or not employment_type:
            return jsonify({'status': 'danger', 'message': 'NIK, Nama, Jenis Kelamin, Tanggal Gabung, Lokasi Penempatan, dan Tipe Karyawan wajib diisi.'}), 400

        # Cek duplikasi NIK
        cursor.execute("SELECT COUNT(*) AS count FROM employees WHERE nik = %s", (nik,)) # Aliaskan COUNT(*)
        nik_count_raw_result = cursor.fetchone()
        print(f"DEBUG: In add_employee_submit, nik_count_raw_result: {nik_count_raw_result}, type: {type(nik_count_raw_result)}")

        nik_exists = False
        if nik_count_raw_result is not None and 'count' in nik_count_raw_result: # Akses dengan kunci 'count'
            try:
                nik_count = nik_count_raw_result['count']
                if nik_count > 0:
                    nik_exists = True
            except Exception as e:
                print(f"ERROR: Unexpected error when processing nik_count_raw_result: {e}. Raw result: {nik_count_raw_result}")

        print(f"DEBUG: After processing, nik_exists: {nik_exists}")

        if nik_exists:
            return jsonify({'status': 'danger', 'message': 'NIK sudah terdaftar!'}), 400

        new_employee_id = str(uuid.uuid4())

        placement_lower = placement_city.lower()
        annual_leave_balance = 0
        roster_leave_balance = 0

        if placement_lower in ANNUAL_LEAVE_CITIES:
            annual_leave_balance = 12
        elif placement_lower in ROSTER_LEAVE_CITIES:
            roster_leave_balance = 12

        # NEW: Logika untuk kolom kontrak
        contract_start_date = None
        contract_end_date = None
        contract_duration_months = None
        contract_renewal_count = 0 # Default untuk kontrak baru

        # Convert hire_date_str to date object
        hire_date = datetime.strptime(hire_date_str, '%Y-%m-%d').date()

        if employment_type == 'PKWTT':
            contract_start_date = hire_date # Biasanya sama dengan hire_date untuk PKWTT
            contract_end_date = None # Tidak ada tanggal berakhir untuk PKWTT
            contract_duration_months = None
            contract_renewal_count = None # Atau 0, tergantung preferensi Anda untuk NULL vs 0
        elif employment_type == 'PKWT':
            contract_start_date_str = request.form.get('contract_start_date', '').strip()
            contract_end_date_str = request.form.get('contract_end_date', '').strip()

            if not contract_start_date_str or not contract_end_date_str:
                return jsonify({'status': 'danger', 'message': 'Tanggal Mulai Kontrak dan Tanggal Berakhir Kontrak wajib diisi untuk PKWT.'}), 400

            try:
                contract_start_date = datetime.strptime(contract_start_date_str, '%Y-%m-%d').date()
                contract_end_date = datetime.strptime(contract_end_date_str, '%Y-%m-%d').date()
            except ValueError:
                return jsonify({'status': 'danger', 'message': 'Format tanggal kontrak tidak valid. Gunakan YYYY-MM-DD.'}), 400

            if contract_end_date <= contract_start_date:
                return jsonify({'status': 'danger', 'message': 'Tanggal Berakhir Kontrak harus setelah Tanggal Mulai Kontrak.'}), 400

            # Calculate duration in months (approximate)
            delta_months = (contract_end_date.year - contract_start_date.year) * 12 + (contract_end_date.month - contract_start_date.month)
            contract_duration_months = delta_months if delta_months > 0 else 1 # Minimal 1 bulan
            contract_renewal_count = 0 # Kontrak awal

        # --- INSERT KE EMPLOYEES DULU (dengan semua kolom yang ada di DB) ---
        query_employee = """
            INSERT INTO employees (
                id, nik, name, gender, hire_date, address, placement_city, origin_city,
                birth_place, birth_date, jabatan, level, golongan, division, department,
                job_description, religion, citizenship, marital_status, pph_status,
                blood_type, email, phone, bpjs_kes_no, bpjs_tk_no, bpjs_pen_no,
                education_level, education_major, training_history, certifications,
                employment_type, id_card_no, family_card_no, npwp_no, emergency_contact,
                manager_id, annual_leave_balance, roster_leave_balance, profile_pic_url,
                contract_start_date, contract_end_date, contract_duration_months, contract_renewal_count,
                created_at, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW()
            )
        """
        cursor.execute(query_employee, (
            new_employee_id,
            nik,
            name,
            gender,
            hire_date,
            request.form.get('address', '').strip(),
            placement_city,
            request.form.get('origin_city', '').strip(),
            request.form.get('birth_place', '').strip(),
            request.form.get('birth_date', '').strip() or None, # Set ke None jika kosong
            request.form.get('jabatan', '').strip(),
            request.form.get('level', '').strip(),
            request.form.get('golongan', '').strip(),
            request.form.get('division', '').strip(),
            request.form.get('department', '').strip(),
            request.form.get('job_description', '').strip(),
            request.form.get('religion', '').strip(),
            request.form.get('citizenship', '').strip(),
            request.form.get('marital_status', '').strip(),
            request.form.get('pph_status', '').strip(),
            request.form.get('blood_type', '').strip(),
            request.form.get('email', '').strip(),
            request.form.get('phone', '').strip(),
            request.form.get('bpjs_kes_no', '').strip(),
            request.form.get('bpjs_tk_no', '').strip(),
            request.form.get('bpjs_pen_no', '').strip(),
            request.form.get('education_level', '').strip(),
            request.form.get('education_major', '').strip(),
            request.form.get('training_history', '').strip(),
            request.form.get('certifications', '').strip(),
            employment_type, # NEW: employment_type
            request.form.get('id_card_no', '').strip(),
            request.form.get('family_card_no', '').strip(),
            request.form.get('npwp_no', '').strip(),
            request.form.get('emergency_contact', '').strip(),
            request.form.get('manager_id') or None, # ID Manajer bisa None
            annual_leave_balance,
            roster_leave_balance,
            '', # Nilai default untuk profile_pic_url
            contract_start_date, # NEW
            contract_end_date, # NEW
            contract_duration_months, # NEW
            contract_renewal_count # NEW
        ))

        # --- KEMUDIAN INSERT KE USERS, LINKING KE NEWLY CREATED EMPLOYEE_ID ---
        new_user_id = str(uuid.uuid4())
        default_password = 'password123' # Ganti dengan password default yang kuat
        hashed_password = generate_password_hash(default_password)

        cursor.execute("""
            INSERT INTO users (id, username, password, role, status, employee_id, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW(), NOW())
        """, (new_user_id, nik, hashed_password, 'karyawan', 'inactive', new_employee_id)) # <--- Mengubah 'active' menjadi 'inactive' di sini

        conn.commit()
        return jsonify({'status': 'success', 'message': 'Karyawan berhasil ditambahkan! Akun pengguna dibuat dengan status TIDAK AKTIF.'})
    except Error as e:
        conn.rollback()
        print(f"ERROR add_employee_submit: {e}")
        return jsonify({'status': 'danger', 'message': f'Gagal menambahkan karyawan: {str(e)}'}), 500
    finally:
        if conn:
            conn.close()

# --- Fungsi untuk mengunggah data karyawan dari CSV ---
@app.route('/employees/upload_csv', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def upload_employees_csv():
    if 'file' not in request.files:
        flash('Tidak ada file yang diunggah.', 'danger')
        return redirect(url_for('employees_list'))

    file = request.files['file']
    if file.filename == '':
        flash('Tidak ada file yang dipilih.', 'danger')
        return redirect(url_for('employees_list'))

    if file and allowed_file(file.filename) and file.filename.endswith('.csv'):
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('employees_list'))

        try:
            cursor = conn.cursor()
            stream = StringIO(file.stream.read().decode("UTF8"))
            reader = csv.DictReader(stream)
            inserted_count = 0
            updated_count = 0
            skipped_count = 0
            errors = []

            # Ambil semua divisi dan departemen yang ada untuk pencarian cepat
            cursor.execute("SELECT id, name FROM divisions")
            divisions_map = {row['name'].lower(): str(row['id']) for row in cursor.fetchall()} # Pastikan ID diubah ke string

            cursor.execute("SELECT id, name FROM departments")
            departments_map = {row['name'].lower(): str(row['id']) for row in cursor.fetchall()} # Pastikan ID diubah ke string


            for row_num, row in enumerate(reader, start=2):
                try:
                    cleaned_row = {k.strip(): v.strip() for k, v in row.items()}

                    # --- Konversi Nama Divisi/Departemen ke ID ---
                    division_id = None
                    department_id = None

                    division_name_from_csv = cleaned_row.get('division_name')
                    if division_name_from_csv:
                        division_id = divisions_map.get(division_name_from_csv.lower())
                        if not division_id:
                            errors.append(f"Baris {row_num}: Nama Divisi '{division_name_from_csv}' tidak ditemukan. Baris ini dilewati.")
                            skipped_count += 1
                            continue # Lewati baris ini jika divisi tidak ditemukan

                    department_name_from_csv = cleaned_row.get('department_name')
                    if department_name_from_csv:
                        department_id = departments_map.get(department_name_from_csv.lower())
                        if not department_id:
                            errors.append(f"Baris {row_num}: Nama Departemen '{department_name_from_csv}' tidak ditemukan. Baris ini dilewati.")
                            skipped_count += 1
                            continue # Lewati baris ini jika departemen tidak ditemukan
                    # --- Akhir Konversi ---

                    # Set default annual_leave_balance to 12 if not provided or invalid in CSV
                    annual_leave_balance = cleaned_row.get('annual_leave_balance')
                    if annual_leave_balance is not None:
                        try:
                            annual_leave_balance = int(float(annual_leave_balance))
                        except ValueError:
                            annual_leave_balance = 12 # Default if invalid
                    else:
                        annual_leave_balance = 12 # Default if not provided

                    # roster_leave_balance dari CSV bisa tetap diambil jika ada,
                    # tapi jatahnya akan dihitung dinamis di detail karyawan
                    roster_leave_balance = cleaned_row.get('roster_leave_balance')
                    if roster_leave_balance is not None:
                        try:
                            roster_leave_balance = int(float(roster_leave_balance))
                        except ValueError:
                            roster_leave_balance = 0 # Default if invalid
                    else:
                        roster_leave_balance = 0 # Default if not provided

                    for key in ['nik', 'name', 'gender', 'birth_place', 'birth_date', 'religion', 'citizenship',
                                'marital_status', 'blood_type', 'email', 'phone', 'address', 'placement_city',
                                'origin_city', 'hire_date', 'jabatan', 'level', 'golongan', 'job_description',
                                'employment_type', # 'annual_leave_balance', 'roster_leave_balance' di handle terpisah
                                'emergency_contact', 'education_level', 'education_major', 'training_history', 'certifications',
                                'id_card_no', 'family_card_no', 'npwp_no', 'pph_status', 'manager_id',
                                'contract_start_date', 'contract_end_date', 'contract_duration_months', 'contract_renewal_count',
                                'division_name', 'department_name']:
                        if key in cleaned_row and cleaned_row[key] == '':
                            cleaned_row[key] = None

                    # Konversi tipe data numerik lainnya
                    for key in ['contract_duration_months', 'contract_renewal_count']:
                        if key in cleaned_row and cleaned_row[key] is not None:
                            try:
                                cleaned_row[key] = int(float(cleaned_row[key]))
                            except ValueError:
                                cleaned_row[key] = None
                                errors.append(f"Baris {row_num} (NIK: {cleaned_row.get('nik', 'N/A')}): Nilai numerik untuk '{key}' tidak valid.")

                    # Konversi string kosong menjadi None untuk kolom yang bisa null
                    for key in ['nik', 'name', 'gender', 'birth_place', 'birth_date', 'religion', 'citizenship',
                                'marital_status', 'blood_type', 'email', 'phone', 'address', 'placement_city',
                                'origin_city', 'hire_date', 'jabatan', 'level', 'golongan', 'job_description',
                                'employment_type', 'annual_leave_balance', 'roster_leave_balance',
                                'emergency_contact', 'education_level', 'education_major', 'training_history', 'certifications',
                                'id_card_no', 'family_card_no', 'npwp_no', 'pph_status', 'manager_id',
                                'contract_start_date', 'contract_end_date', 'contract_duration_months', 'contract_renewal_count',
                                'division_name', 'department_name']: # Tambahkan semua kolom dari CSV
                        if key in cleaned_row and cleaned_row[key] == '':
                            cleaned_row[key] = None

                    # Konversi tipe data numerik
                    for key in ['annual_leave_balance', 'roster_leave_balance', 'contract_duration_months', 'contract_renewal_count']:
                        if key in cleaned_row and cleaned_row[key] is not None:
                            try:
                                cleaned_row[key] = int(float(cleaned_row[key])) # Handle float from Excel
                            except ValueError:
                                cleaned_row[key] = None # Set to None if conversion fails
                                errors.append(f"Baris {row_num} (NIK: {cleaned_row.get('nik', 'N/A')}): Nilai numerik untuk '{key}' tidak valid.")


                    # Konversi tanggal
                    for date_key in ['birth_date', 'hire_date', 'contract_start_date', 'contract_end_date']:
                        if date_key in cleaned_row and cleaned_row[date_key]:
                            try:
                                cleaned_row[date_key] = datetime.strptime(cleaned_row[date_key], '%Y-%m-%d').date()
                            except ValueError:
                                try: # Coba format lain jika gagal
                                    cleaned_row[date_key] = datetime.strptime(cleaned_row[date_key], '%d-%m-%Y').date()
                                except ValueError:
                                    cleaned_row[date_key] = None # Set to None if invalid date format
                                    errors.append(f"Baris {row_num} (NIK: {cleaned_row.get('nik', 'N/A')}): Format tanggal {date_key} tidak valid.")

                    # Cek apakah NIK sudah ada
                    cursor.execute("SELECT id FROM employees WHERE nik = %s", (cleaned_row.get('nik'),))
                    existing_employee = cursor.fetchone()

                    if existing_employee:
                        # Update karyawan yang sudah ada
                        employee_id = existing_employee[0]
                        cursor.execute("""
                            UPDATE employees SET
                                name = %s, gender = %s, birth_place = %s, birth_date = %s, religion = %s,
                                citizenship = %s, marital_status = %s, blood_type = %s, email = %s, phone = %s,
                                address = %s, placement_city = %s, origin_city = %s, hire_date = %s, jabatan = %s,
                                level = %s, golongan = %s, job_description = %s, employment_type = %s,
                                annual_leave_balance = %s, roster_leave_balance = %s,
                                emergency_contact = %s,
                                education_level = %s, education_major = %s, training_history = %s, certifications = %s,
                                id_card_no = %s, family_card_no = %s, npwp_no = %s, pph_status = %s, manager_id = %s,
                                contract_start_date = %s, contract_end_date = %s, contract_duration_months = %s, contract_renewal_count = %s,
                                division_id = %s, department_id = %s, updated_at = NOW(),
                                division = %s, department = %s
                            WHERE id = %s
                        """, (
                            cleaned_row.get('name'), cleaned_row.get('gender'), cleaned_row.get('birth_place'), cleaned_row.get('birth_date'), cleaned_row.get('religion'),
                            cleaned_row.get('citizenship'), cleaned_row.get('marital_status'), cleaned_row.get('blood_type'), cleaned_row.get('email'), cleaned_row.get('phone'),
                            cleaned_row.get('address'), cleaned_row.get('placement_city'), cleaned_row.get('origin_city'), cleaned_row.get('hire_date'), cleaned_row.get('jabatan'),
                            cleaned_row.get('level'), cleaned_row.get('golongan'), cleaned_row.get('job_description'), cleaned_row.get('employment_type'),
                            annual_leave_balance, roster_leave_balance, # annual_leave_balance dan roster_leave_balance
                            cleaned_row.get('emergency_contact'),
                            cleaned_row.get('education_level'), cleaned_row.get('education_major'), cleaned_row.get('training_history'), cleaned_row.get('certifications'),
                            cleaned_row.get('id_card_no'), cleaned_row.get('family_card_no'), cleaned_row.get('npwp_no'), cleaned_row.get('pph_status'),
                            cleaned_row.get('manager_id') if cleaned_row.get('manager_id') else None,
                            cleaned_row.get('contract_start_date'), cleaned_row.get('contract_end_date'), cleaned_row.get('contract_duration_months'), cleaned_row.get('contract_renewal_count'),
                            division_id, department_id,
                            division_name_from_csv, department_name_from_csv,
                            employee_id
                        ))
                        updated_count += 1
                    else:
                        # Tambah karyawan baru
                        employee_id = str(uuid.uuid4())
                        cursor.execute("""
                            INSERT INTO employees (
                                id, nik, name, gender, birth_place, birth_date, religion, citizenship, marital_status,
                                blood_type, email, phone, address, placement_city, origin_city, hire_date, jabatan,
                                level, golongan, job_description, employment_type, annual_leave_balance, roster_leave_balance,
                                emergency_contact, education_level, education_major, training_history, certifications, id_card_no,
                                family_card_no, npwp_no, pph_status, manager_id,
                                contract_start_date, contract_end_date, contract_duration_months, contract_renewal_count,
                                division_id, department_id, created_at, updated_at,
                                division, department
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                                      %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW(),
                                      %s, %s)
                        """, (
                            employee_id,
                            cleaned_row.get('nik'), cleaned_row.get('name'), cleaned_row.get('gender'), cleaned_row.get('birth_place'), cleaned_row.get('birth_date'),
                            cleaned_row.get('religion'), cleaned_row.get('citizenship'), cleaned_row.get('marital_status'), cleaned_row.get('blood_type'),
                            cleaned_row.get('email'), cleaned_row.get('phone'), cleaned_row.get('address'), cleaned_row.get('placement_city'),
                            cleaned_row.get('origin_city'), cleaned_row.get('hire_date'), cleaned_row.get('jabatan'), cleaned_row.get('level'), cleaned_row.get('golongan'),
                            cleaned_row.get('job_description'), cleaned_row.get('employment_type'),
                            annual_leave_balance, roster_leave_balance, # annual_leave_balance dan roster_leave_balance
                            cleaned_row.get('emergency_contact'),
                            cleaned_row.get('education_level'), cleaned_row.get('education_major'), cleaned_row.get('training_history'), cleaned_row.get('certifications'),
                            cleaned_row.get('id_card_no'), cleaned_row.get('family_card_no'), cleaned_row.get('npwp_no'), cleaned_row.get('pph_status'),
                            cleaned_row.get('manager_id') if cleaned_row.get('manager_id') else None,
                            cleaned_row.get('contract_start_date'), cleaned_row.get('contract_end_date'), cleaned_row.get('contract_duration_months'), cleaned_row.get('contract_renewal_count'),
                            division_id, department_id,
                            division_name_from_csv, department_name_from_csv
                        ))
                        inserted_count += 1
                except KeyError as ke:
                    errors.append(f"Baris {row_num}: Kolom penting hilang: {ke}. Baris dilewati.")
                    skipped_count += 1
                except Exception as ex:
                    errors.append(f"Baris {row_num} (NIK: {cleaned_row.get('nik', 'N/A')}): Kesalahan memproses: {ex}. Baris dilewati.")
                    skipped_count += 1

            conn.commit()
            flash(f'Unggah CSV berhasil! Ditambahkan: {inserted_count}, Diperbarui: {updated_count}, Dilewati: {skipped_count}.', 'success')
            if errors:
                flash('Beberapa baris memiliki kesalahan: ' + '; '.join(errors), 'warning')

        except Error as e:
            conn.rollback()
            print(f"ERROR upload_employees_csv: {e}")
            flash(f"Gagal mengunggah file CSV: {e}", "danger")
        finally:
            if conn:
                conn.close()
    else:
        flash('File yang diunggah bukan CSV yang valid atau format tidak diizinkan.', 'danger')
    return redirect(url_for('employees_list'))

# --- Fungsi untuk mengunduh template CSV karyawan ---
@app.route('/employees/download_template')
@login_required
@role_required(['admin', 'hrd'])
def download_employee_template():
    # Nama file template CSV
    csv_filename = "employee_template.csv"
    # Header kolom yang diharapkan - Sekarang meminta NAMA Divisi dan Departemen
    fieldnames = [
        "nik", "name", "gender", "birth_place", "birth_date", "religion", "citizenship",
        "marital_status", "blood_type", "email", "phone", "address", "placement_city",
        "origin_city", "hire_date", "jabatan", "level", "golongan", "job_description",
        "employment_type", "annual_leave_balance", "roster_leave_balance",
        "emergency_contact", # Menggunakan satu kolom emergency_contact
        "education_level", "education_major", "training_history", "certifications",
        "id_card_no", "family_card_no", "npwp_no", "pph_status", "manager_id",
        "contract_start_date", "contract_end_date", "contract_duration_months", "contract_renewal_count",
        "division_name", # KOREKSI: Sekarang meminta nama divisi
        "department_name" # KOREKSI: Sekarang meminta nama departemen
    ]

    # Buat respons CSV
    si = StringIO()
    writer = csv.DictWriter(si, fieldnames=fieldnames)

    writer.writeheader()
    # Anda bisa menambahkan baris contoh jika diperlukan
    # writer.writerow({
    #     'nik': '12345', 'name': 'John Doe', 'gender': 'Laki-laki', 'birth_place': 'Jakarta', 'birth_date': '1990-01-15',
    #     'religion': 'Islam', 'citizenship': 'Indonesia', 'marital_status': 'Belum Menikah', 'blood_type': 'A',
    #     'email': 'john.doe@example.com', 'phone': '08123456789', 'address': 'Jl. Contoh No. 1', 'placement_city': 'Jakarta',
    #     'origin_city': 'Jakarta', 'hire_date': '2020-03-01', 'jabatan': 'Staff', 'level': 'Junior', 'golongan': 'III/A',
    #     'job_description': 'Melakukan tugas harian', 'employment_type': 'Full-time', 'annual_leave_balance': 12, 'roster_leave_balance': 0,
    #     'emergency_contact': 'Jane Doe (08123456780, Istri)', 'education_level': 'S1', 'education_major': 'Informatika',
    #     'training_history': 'Pelatihan A, Pelatihan B', 'certifications': 'Sertifikasi X', 'id_card_no': '1234567890123456',
    #     'family_card_no': '6543210987654321', 'npwp_no': '123456789012345', 'pph_status': 'TK/0', 'manager_id': '',
    #     'contract_start_date': '2020-03-01', 'contract_end_date': '2023-03-01', 'contract_duration_months': 36, 'contract_renewal_count': 2,
    #     'division_name': 'IT', # Contoh nama divisi
    #     'department_name': 'Pengembangan Software' # Contoh nama departemen
    # })

    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = f"attachment; filename={csv_filename}"
    output.headers["Content-type"] = "text/csv"
    return output

# Rute BARU: Mengambil data pengguna untuk modal edit (GET)
@app.route('/get_user_data_for_edit_modal/<id>', methods=['GET'])
@login_required
@role_required(['admin'])
def get_user_data_for_edit_modal(id):
    conn = get_mysql_connection()
    user_data = None
    employee_data_for_user = None
    unlinked_employees = get_unlinked_employees_for_modal()
    user_roles = get_available_roles_for_modal()

    if not conn:
        return jsonify({'status': 'error', 'message': 'Koneksi database gagal.'}), 500

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE id = %s", (id,))
        user_data = cursor.fetchone()

        if not user_data:
            return jsonify({'status': 'error', 'message': 'Pengguna tidak ditemukan.'}), 404

        # Jika pengguna memiliki employee_id, ambil data karyawannya
        if user_data.get('employee_id'):
            cursor.execute("SELECT id, name, nik, jabatan FROM employees WHERE id = %s", (user_data['employee_id'],))
            employee_data_for_user = cursor.fetchone()
            # Tambahkan karyawan yang sudah terhubung ke daftar unlinked_employees
            # agar bisa dipilih kembali jika di-unlink dari pengguna lain
            if employee_data_for_user:
                # Pastikan tidak ada duplikasi sebelum menambahkan
                if not any(emp['id'] == employee_data_for_user['id'] for emp in unlinked_employees):
                    unlinked_employees.insert(0, {
                        'id': employee_data_for_user['id'],
                        'full_name': employee_data_for_user['name'],
                        'nik': employee_data_for_user['nik'],
                        'jabatan': employee_data_for_user['jabatan']
                    })
                unlinked_employees.sort(key=lambda x: x['full_name'].lower())

        # Mengonversi objek datetime ke string jika ada
        if user_data.get('last_login'):
            user_data['last_login'] = user_data['last_login'].strftime('%Y-%m-%d %H:%M:%S')
        if user_data.get('created_at'):
            user_data['created_at'] = user_data['created_at'].strftime('%Y-%m-%d %H:%M:%S')
        if user_data.get('updated_at'):
            user_data['updated_at'] = user_data['updated_at'].strftime('%Y-%m-%d %H:%M:%S')

        return jsonify({
            'status': 'success',
            'user_data': user_data,
            'employee_data_for_user': employee_data_for_user,
            'user_roles': user_roles,
            'unlinked_employees': unlinked_employees
        })

    except Error as e:
        print(f"ERROR get_user_data_for_edit_modal: {e}")
        return jsonify({'status': 'error', 'message': f'Gagal mengambil data pengguna: {str(e)}'}), 500
    finally:
        if conn:
            conn.close()


# --- Manajemen Divisi ---
@app.route('/divisions')
@login_required
@role_required(['admin', 'hrd'])
def divisions_list():
    # Redirect ke halaman struktur organisasi gabungan
    return redirect(url_for('organization_structure', active_tab='divisions'))

@app.route('/divisions/add', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def divisions_add():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    employees = get_all_employees_general_dropdown() # Untuk dropdown kepala divisi

    if request.method == 'POST':
        name = request.form['name'].strip()
        head_employee_id = request.form.get('head_employee_id')
        if head_employee_id == '':
            head_employee_id = None

        if not name:
            flash('Nama divisi wajib diisi.', 'danger')
            return redirect(url_for('divisions_add'))

        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('divisions_add'))
        try:
            cursor = conn.cursor()
            division_id = str(uuid.uuid4())
            cursor.execute("INSERT INTO divisions (id, name, head_employee_id) VALUES (%s, %s, %s)",
                           (division_id, name, head_employee_id))
            conn.commit()
            flash('Divisi berhasil ditambahkan!', 'success')
            return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan
        except Error as e:
            conn.rollback()
            print(f"ERROR divisions_add: Gagal menambahkan divisi: {e}")
            flash(f"Gagal menambahkan divisi: {e}", "danger")
        finally:
            if conn:
                conn.close()

    return render_template(f'{current_user_role}/division_form.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           employees=employees,
                           division=None, # Untuk form tambah, division adalah None
                           css_version=css_version,
                           now=datetime.now())

@app.route('/divisions/edit/<division_id>', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def divisions_edit(division_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    division = None
    employees = get_all_employees_general_dropdown()
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, head_employee_id FROM divisions WHERE id = %s", (division_id,))
        division = cursor.fetchone()

        if not division:
            flash('Divisi tidak ditemukan.', 'danger')
            return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan

        if request.method == 'POST':
            name = request.form['name'].strip()
            head_employee_id = request.form.get('head_employee_id')
            if head_employee_id == '':
                head_employee_id = None

            if not name:
                flash('Nama divisi wajib diisi.', 'danger')
                return redirect(url_for('divisions_edit', division_id=division_id))

            cursor.execute("UPDATE divisions SET name = %s, head_employee_id = %s WHERE id = %s",
                           (name, head_employee_id, division_id))
            conn.commit()
            flash('Divisi berhasil diperbarui!', 'success')
            return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan

    except Error as e:
        conn.rollback()
        print(f"ERROR divisions_edit: Gagal memperbarui divisi: {e}")
        flash(f"Gagal memperbarui divisi: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/division_form.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           employees=employees,
                           division=division, # Teruskan data divisi untuk form edit
                           css_version=css_version,
                           now=datetime.now())

@app.route('/divisions/delete/<division_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def divisions_delete(division_id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan
    try:
        cursor = conn.cursor()
        # Periksa apakah ada departemen yang terkait dengan divisi ini
        cursor.execute("SELECT COUNT(*) FROM departments WHERE division_id = %s", (division_id,))
        department_count = cursor.fetchone()[0]
        if department_count > 0:
            flash('Tidak dapat menghapus divisi karena masih ada departemen yang terkait. Hapus departemen terlebih dahulu.', 'danger')
            return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan

        cursor.execute("DELETE FROM divisions WHERE id = %s", (division_id,))
        conn.commit()
        flash('Divisi berhasil dihapus!', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR divisions_delete: Gagal menghapus divisi: {e}")
        flash(f"Gagal menghapus divisi: {e}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('organization_structure', active_tab='divisions')) # Redirect ke halaman gabungan


# --- Manajemen Departemen ---
@app.route('/departments')
@login_required
@role_required(['admin', 'hrd'])
def departments_list():
    # Redirect ke halaman struktur organisasi gabungan
    return redirect(url_for('organization_structure', active_tab='departments'))

@app.route('/departments/add', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def departments_add():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    divisions = get_all_divisions() # Menggunakan get_all_divisions
    employees = get_all_employees_general_dropdown() # Untuk dropdown kepala departemen

    if request.method == 'POST':
        name = request.form['name'].strip()
        division_id = request.form.get('division_id')
        head_employee_id = request.form.get('head_employee_id')

        if head_employee_id == '':
            head_employee_id = None
        if division_id == '':
            division_id = None

        if not name or not division_id:
            flash('Nama departemen dan Divisi wajib diisi.', 'danger')
            return redirect(url_for('departments_add'))

        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('departments_add'))
        try:
            cursor = conn.cursor()
            department_id = str(uuid.uuid4())
            cursor.execute("INSERT INTO departments (id, name, division_id, head_employee_id) VALUES (%s, %s, %s, %s)",
                           (department_id, name, division_id, head_employee_id))
            conn.commit()
            flash('Departemen berhasil ditambahkan!', 'success')
            return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan
        except Error as e:
            conn.rollback()
            print(f"ERROR departments_add: Gagal menambahkan departemen: {e}")
            flash(f"Gagal menambahkan departemen: {e}", "danger")
        finally:
            if conn:
                conn.close()

    return render_template(f'{current_user_role}/department_form.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           divisions=divisions,
                           employees=employees,
                           department=None, # Untuk form tambah, department adalah None
                           css_version=css_version,
                           now=datetime.now())

@app.route('/departments/edit/<department_id>', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def departments_edit(department_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    department = None
    divisions = get_all_divisions() # Menggunakan get_all_divisions
    employees = get_all_employees_general_dropdown()

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT id, name, division_id, head_employee_id FROM departments WHERE id = %s", (department_id,))
        department = cursor.fetchone()

        if not department:
            flash('Departemen tidak ditemukan.', 'danger')
            return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan

        if request.method == 'POST':
            name = request.form['name'].strip()
            division_id = request.form.get('division_id')
            head_employee_id = request.form.get('head_employee_id')

            if head_employee_id == '':
                head_employee_id = None
            if division_id == '':
                division_id = None

            if not name or not division_id:
                flash('Nama departemen dan Divisi wajib diisi.', 'danger')
                return redirect(url_for('departments_edit', department_id=department_id))

            cursor.execute("UPDATE departments SET name = %s, division_id = %s, head_employee_id = %s WHERE id = %s",
                           (name, division_id, head_employee_id, department_id))
            conn.commit()
            flash('Departemen berhasil diperbarui!', 'success')
            return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan

    except Error as e:
        conn.rollback()
        print(f"ERROR departments_edit: Gagal memperbarui departemen: {e}")
        flash(f"Gagal memperbarui departemen: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/department_form.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           divisions=divisions,
                           employees=employees,
                           department=department, # Teruskan data departemen untuk form edit
                           css_version=css_version,
                           now=datetime.now())

@app.route('/departments/delete/<department_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def departments_delete(department_id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan
    try:
        cursor = conn.cursor()
        # Periksa apakah ada karyawan yang terkait dengan departemen ini
        cursor.execute("SELECT COUNT(*) FROM employees WHERE department_id = %s", (department_id,))
        employee_count = cursor.fetchone()[0]
        if employee_count > 0:
            flash('Tidak dapat menghapus departemen karena masih ada karyawan yang terkait. Pindahkan karyawan terlebih dahulu.', 'danger')
            return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan

        cursor.execute("DELETE FROM departments WHERE id = %s", (department_id,))
        conn.commit()
        flash('Departemen berhasil dihapus!', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR departments_delete: Gagal menghapus departemen: {e}")
        flash(f"Gagal menghapus departemen: {e}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('organization_structure', active_tab='departments')) # Redirect ke halaman gabungan

# --- NEW: Rute Gabungan untuk Struktur Organisasi (Divisi & Departemen) ---
@app.route('/organization_structure')
@login_required
@role_required(['admin', 'hrd'])
def organization_structure():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    divisions = []
    departments = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            # Ambil data Divisi
            cursor.execute("""
                SELECT d.id, d.name, d.head_employee_id, e.name AS head_employee_name
                FROM divisions d
                LEFT JOIN employees e ON d.head_employee_id = e.id
                ORDER BY d.name ASC
            """)
            divisions = cursor.fetchall()

            # Ambil data Departemen
            # KOREKSI SINTAKS SQL DI BAWAH INI
            cursor.execute("""
                SELECT
                    dept.id,
                    dept.name,
                    dept.division_id,
                    divs.name AS division_name, -- Menggunakan alias 'divs' yang jelas
                    dept.head_employee_id,
                    e.name AS head_employee_name
                FROM
                    departments dept
                LEFT JOIN
                    divisions divs ON dept.division_id = divs.id -- Alias 'divs' didefinisikan di sini
                LEFT JOIN
                    employees e ON dept.head_employee_id = e.id
                ORDER BY
                    divs.name ASC, dept.name ASC
            """)
            departments = cursor.fetchall()

        except Error as e:
            print(f"ERROR organization_structure: Gagal mengambil data struktur organisasi: {e}")
            flash(f"Gagal memuat struktur organisasi: {e}", "danger")
        finally:
            if conn:
                conn.close()

    # Tentukan tab aktif berdasarkan parameter URL
    active_tab = request.args.get('active_tab', 'divisions') # Default ke tab divisi

    return render_template(f'{current_user_role}/organization_structure.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           divisions=divisions,
                           departments=departments,
                           active_tab=active_tab,
                           css_version=css_version,
                           now=datetime.now())

# Rute UNTUK MANAJEMEN PENGGUNA
@app.route('/users_management')
@login_required
@role_required(['admin'])
def users_management():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data['role']

    users = []
    employees_for_dropdown = [] # Ini akan diisi oleh JS, tapi kita tetap kirim data dasarnya

    link_employee_id = request.args.get('link_employee_id')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template(f'{current_user_role}/users_management.html',
                               user=current_user_data,
                               current_user_display_name=current_user_display_name,
                               current_user_display_jabatan=current_user_display_jabatan,
                               users=users,
                               employees_for_dropdown=employees_for_dropdown,
                               link_employee_id=link_employee_id,
                               css_version=css_version,
                               now=datetime.now())
    try:
        cursor = conn.cursor(dictionary=True)
        # Pastikan kita mengambil employee_name dan nik dengan LEFT JOIN
        cursor.execute("""
            SELECT u.id, u.username, u.role, u.status, u.employee_id,
                   e.name AS employee_name, e.nik AS employee_nik # Pastikan alias ini ada
            FROM users u
            LEFT JOIN employees e ON u.employee_id = e.id
            ORDER BY u.username ASC
        """)
        users = cursor.fetchall()

        # Ambil semua karyawan untuk dropdown (akan difilter oleh JS)
        cursor.execute("SELECT id, name, nik FROM employees ORDER BY name ASC")
        all_employees = cursor.fetchall()
        employees_for_dropdown = all_employees # Kirim semua ke template, JS yang akan memfilter

    except Error as e:
        print(f"ERROR users_management: {e}")
        flash(f"Gagal memuat data pengguna: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/users_management.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           users=users,
                           employees_for_dropdown=employees_for_dropdown, # Teruskan ini
                           link_employee_id=link_employee_id,
                           css_version=css_version,
                           now=datetime.now())

# Rute untuk menambah pengguna baru
@app.route('/add_user', methods=['POST'])
@login_required
@role_required(['admin'])
def add_user():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        status = request.form['status']
        employee_id = request.form.get('employee_id')

        # --- DEBUGGING PRINT START ---
        print(f"\nDEBUG add_user: Attempting to add user:")
        print(f"  Username: {username}")
        print(f"  Role: {role}, Status: {status}")
        print(f"  Employee ID from form: {employee_id}")
        # --- DEBUGGING PRINT END ---

        # Jika employee_id adalah string 'None', ubah menjadi None Python
        if employee_id == 'None' or employee_id == '':
            employee_id = None
            # --- DEBUGGING PRINT START ---
            print(f"  Employee ID after 'None' check: {employee_id}")
            # --- DEBUGGING PRINT END ---


        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        user_id = str(uuid.uuid4())

        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('users_management'))

        try:
            cursor = conn.cursor()
            # Cek apakah username sudah ada
            cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
            existing_user = cursor.fetchone()
            if existing_user:
                flash('Username sudah ada. Silakan gunakan username lain.', 'danger')
                # --- DEBUGGING PRINT START ---
                print(f"DEBUG: Add user failed - Username '{username}' already exists (ID: {existing_user['id']}).")
                # --- DEBUGGING PRINT END ---
                return redirect(url_for('users_management'))

            # Cek apakah employee_id sudah terhubung ke user lain (jika employee_id tidak None)
            if employee_id:
                cursor.execute("SELECT id FROM users WHERE employee_id = %s", (employee_id,))
                existing_linked_user = cursor.fetchone()
                if existing_linked_user:
                    flash('Karyawan ini sudah terhubung ke akun pengguna lain.', 'danger')
                    # --- DEBUGGING PRINT START ---
                    print(f"DEBUG: Add user failed - Employee ID '{employee_id}' already linked to user ID: {existing_linked_user['id']}.")
                    # --- DEBUGGING PRINT END ---
                    return redirect(url_for('users_management'))

            # Masukkan pengguna baru ke database
            # KOREKSI FINAL: Ganti 'password_hash' menjadi 'password'
            cursor.execute("""
                INSERT INTO users (id, username, password, role, status, employee_id, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, NOW(), NOW())
            """, (user_id, username, hashed_password, role, status, employee_id))
            conn.commit()
            flash('Pengguna baru berhasil ditambahkan!', 'success')

            # --- DEBUGGING PRINT START ---
            print(f"DEBUG: Successfully added user: {username}, Role: {role}, Employee ID: {employee_id}, User ID: {user_id}")
            # --- DEBUGGING PRINT END ---

        except Error as e:
            conn.rollback()
            print(f"ERROR add_user: Gagal menambah pengguna: {e}")
            flash(f"Gagal menambah pengguna: {e}", "danger")
        finally:
            if conn:
                conn.close()
    return redirect(url_for('users_management'))

# NEW ROUTE: Untuk mendapatkan daftar karyawan yang belum terhubung ke akun pengguna
@app.route('/get_unlinked_employees')
@login_required
@role_required(['admin'])
def get_unlinked_employees():
    # Ambil user_id yang sedang diedit, jika ada.
    # Ini penting agar karyawan yang sudah terhubung dengan user tersebut tetap muncul di dropdown.
    user_id_being_edited = request.args.get('user_id')

    conn = get_mysql_connection()
    if not conn:
        return jsonify([]) # Kembalikan list kosong jika koneksi gagal

    try:
        cursor = conn.cursor(dictionary=True)

        # Query untuk mengambil semua karyawan
        query = "SELECT id, name, nik FROM employees ORDER BY name ASC"
        cursor.execute(query)
        all_employees = cursor.fetchall()

        # Ambil semua employee_id yang sudah terhubung ke user
        # Kecualikan employee_id yang terhubung ke user_id_being_edited (jika ada)
        linked_employee_ids_query = "SELECT employee_id FROM users WHERE employee_id IS NOT NULL"
        linked_params = []
        if user_id_being_edited and user_id_being_edited != 'null': # Pastikan bukan string 'null' dari JS
            linked_employee_ids_query += " AND id != %s"
            linked_params.append(user_id_being_edited)

        cursor.execute(linked_employee_ids_query, tuple(linked_params))
        linked_employee_ids = {row['employee_id'] for row in cursor.fetchall()}

        # Filter karyawan: hanya yang belum terhubung ATAU yang sedang terhubung dengan user yang diedit
        # (yang terakhir sudah otomatis tidak masuk linked_employee_ids jika user_id_being_edited valid)
        unlinked_or_current_employee = [
            emp for emp in all_employees if emp['id'] not in linked_employee_ids
        ]

        return jsonify(unlinked_or_current_employee)

    except Error as e:
        print(f"ERROR get_unlinked_employees: {e}")
        return jsonify([])
    finally:
        if conn:
            conn.close()

# Rute untuk mengedit pengguna
@app.route('/edit_user/<id>', methods=['POST'])
@login_required
@role_required(['admin'])
def edit_user(id):
    if request.method == 'POST':
        username = request.form['username']
        role = request.form['role']
        status = request.form['status']
        # NEW: Ambil employee_id dari form. Ini bisa kosong jika tidak dipilih.
        new_employee_id = request.form.get('employee_id')

        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('users_management'))

        try:
            cursor = conn.cursor(dictionary=True)

            # Ambil data pengguna yang ada
            cursor.execute("SELECT employee_id FROM users WHERE id = %s", (id,))
            current_user_data = cursor.fetchone()

            # Tentukan employee_id yang akan disimpan
            employee_id_to_save = current_user_data['employee_id'] # Default: pertahankan yang sudah ada

            # Jika ada new_employee_id yang dikirim dari form (tidak kosong)
            if new_employee_id and new_employee_id != 'None': # 'None' string jika opsi kosong dipilih
                employee_id_to_save = new_employee_id
            elif new_employee_id == 'None': # Jika secara eksplisit dipilih opsi kosong
                employee_id_to_save = None
            # Jika new_employee_id adalah string kosong, pertahankan employee_id yang sudah ada
            # Ini penting agar tidak memutus koneksi jika dropdown tidak diubah.
            # Jika new_employee_id adalah '', employee_id_to_save tetap current_user_data['employee_id']

            # Perbarui data pengguna
            cursor.execute("""
                UPDATE users
                SET username = %s, role = %s, status = %s, employee_id = %s, updated_at = NOW()
                WHERE id = %s
            """, (username, role, status, employee_id_to_save, id))
            conn.commit()
            flash('Pengguna berhasil diperbarui!', 'success')

        except Error as e:
            conn.rollback()
            print(f"ERROR edit_user: Gagal memperbarui pengguna: {e}")
            flash(f"Gagal memperbarui pengguna: {e}", "danger")
        finally:
            if conn:
                conn.close()
    return redirect(url_for('users_management'))

@app.route('/delete_user/<id>', methods=['POST'])
@login_required
@role_required(['admin'])
def delete_user(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('users_management'))
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = %s", (id,))
        conn.commit()
        flash('Pengguna berhasil dihapus.', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR delete_user: {e}")
        flash(f"Gagal menghapus pengguna: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('users_management'))

@app.route('/reset_user_password/<id>', methods=['POST'])
@login_required
@role_required(['admin'])
def reset_user_password(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('users_management'))
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT username FROM users WHERE id = %s", (id,))
        user_to_reset = cursor.fetchone()
        if not user_to_reset:
            flash('Pengguna tidak ditemukan.', 'danger')
            return redirect(url_for('users_management'))

        new_password = 'password123'
        hashed_password = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password = %s, updated_at = NOW() WHERE id = %s", (hashed_password, id))
        conn.commit()
        flash(f"Password untuk pengguna '{user_to_reset['username']}' berhasil direset menjadi '{new_password}'.", 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR reset_user_password: {e}")
        flash(f"Gagal mereset password pengguna: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('users_management'))

@app.route('/toggle_user_status/<id>', methods=['POST'])
@login_required
@role_required(['admin'])
def toggle_user_status(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('users_management'))
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT username, status FROM users WHERE id = %s", (id,))
        user_to_toggle = cursor.fetchone()

        if not user_to_toggle:
            flash('Pengguna tidak ditemukan.', 'danger')
            return redirect(url_for('users_management'))

        new_status = ''
        if user_to_toggle['status'] == 'active':
            new_status = 'blocked'
            message_action = 'diblokir'
        elif user_to_toggle['status'] == 'blocked':
            new_status = 'active'
            message_action = 'diaktifkan'
        elif user_to_toggle['status'] == 'inactive':
            new_status = 'active'
            message_action = 'diaktifkan'
        else:
            new_status = 'active'
            message_action = 'diaktifkan'

        cursor.execute("UPDATE users SET status = %s, updated_at = NOW() WHERE id = %s", (new_status, id))
        conn.commit()
        flash(f"Status pengguna '{user_to_toggle['username']}' berhasil {message_action}.", 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR toggle_user_status: {e}")
        flash(f"Gagal mengubah status pengguna: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('users_management'))

@app.route('/manage_flyers_announcements', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def manage_flyers_announcements():
    conn = get_mysql_connection()
    announcements = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            if request.method == 'POST':
                title = request.form['title']
                source = request.form['source']
                file = request.files.get('file')
                file_url = None
                file_name = None

                if file and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    unique_filename = f"{uuid.uuid4().hex}_{filename}"
                    file_path = os.path.join(app.config['UPLOAD_FOLDER_ANNOUNCEMENTS'], unique_filename)
                    file.save(file_path)
                    file_url = url_for('static', filename=f'uploads/announcements/{unique_filename}')
                    file_name = filename

                created_by_name = g.current_user_display_name

                cursor.execute("""
                    INSERT INTO announcements (id, title, source, file_name, file_url, created_by_name, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                """, (str(uuid.uuid4()), title, source, file_name, file_url, created_by_name))
                conn.commit()
                flash('Pengumuman/Flyer berhasil ditambahkan!', 'success')
                return redirect(url_for('manage_flyers_announcements'))

            # Ambil semua pengumuman untuk ditampilkan
            cursor.execute("SELECT id, title, source, file_name, file_url, created_by_name, created_at FROM announcements ORDER BY created_at DESC")
            announcements_raw = cursor.fetchall()
            announcements = []
            for ann in announcements_raw:
                if isinstance(ann['created_at'], datetime):
                    ann['created_at_formatted'] = ann['created_at'].strftime('%d %B %Y %H:%M')
                else:
                    try:
                        ann_datetime = datetime.strptime(str(ann['created_at']), '%Y-%m-%d %H:%M:%S')
                        ann['created_at_formatted'] = ann_datetime.strftime('%d %B %Y %H:%M')
                    except ValueError:
                        ann['created_at_formatted'] = str(ann['created_at'])

                # Tambahkan informasi tipe file
                ann['file_type'] = 'image' if ann['file_name'] and is_image_file(ann['file_name']) else 'other'
                announcements.append(ann)


        except Error as e:
            conn.rollback()
            print(f"ERROR manage_flyers_announcements: {e}")
            flash(f"Terjadi kesalahan: {str(e)}", "danger")
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/manage_flyers_announcements.html',
                           announcements=announcements,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/delete_announcement/<id>', methods=['POST'])
@login_required
@role_required(['admin'])
def delete_announcement(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('manage_flyers_announcements'))
    try:
        cursor = conn.cursor(dictionary=True)
        # Dapatkan file_url untuk menghapus file dari server
        cursor.execute("SELECT file_url FROM announcements WHERE id = %s", (id,))
        announcement = cursor.fetchone()

        if announcement and announcement['file_url']:
            relative_path = announcement['file_url'].replace(url_for('static', filename=''), 'static/')
            file_path = os.path.join(app.root_path, relative_path)
            if os.path.exists(file_path):
                os.remove(file_path)
                print(f"DEBUG: File '{file_path}' berhasil dihapus.")
            else:
                print(f"WARNING: File tidak ditemukan di path: {file_path}")

        cursor.execute("DELETE FROM announcements WHERE id = %s", (id,))
        conn.commit()
        flash('Pengumuman/Flyer berhasil dihapus.', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR delete_announcement: {e}")
        flash(f"Gagal menghapus pengumuman/flyer: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('manage_flyers_announcements'))

@app.route('/manage_holidays', methods=['GET', 'POST'])
@login_required
@role_required(['admin', 'hrd'])
def manage_holidays():
    conn = get_mysql_connection()
    holidays = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            if request.method == 'POST':
                holiday_date_str = request.form['holiday_date']
                holiday_name = request.form['holiday_name']
                holiday_type = request.form['holiday_type']

                if not holiday_date_str or not holiday_name or not holiday_type:
                    flash('Semua field wajib diisi.', 'danger')
                    return redirect(url_for('manage_holidays'))

                try:
                    holiday_date = datetime.strptime(holiday_date_str, '%Y-%m-%d').date()
                except ValueError:
                    flash('Format tanggal tidak valid. Gunakan YYYY-MM-DD.', 'danger')
                    return redirect(url_for('manage_holidays'))

                new_holiday_id = str(uuid.uuid4())
                cursor.execute("""
                    INSERT INTO company_holidays (id, holiday_date, holiday_name, holiday_type, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                """, (new_holiday_id, holiday_date, holiday_name, holiday_type))
                conn.commit()
                flash('Libur berhasil ditambahkan!', 'success')
                return redirect(url_for('manage_holidays'))

            # Ambil semua libur untuk ditampilkan
            cursor.execute("SELECT id, holiday_date, holiday_name, holiday_type FROM company_holidays ORDER BY holiday_date ASC")
            holidays_raw = cursor.fetchall()
            for h in holidays_raw:
                h['holiday_date_formatted'] = h['holiday_date'].strftime('%d %b %Y')
                holidays.append(h)

        except Error as e:
            conn.rollback()
            print(f"ERROR manage_holidays: {e}")
            flash(f"Terjadi kesalahan: {str(e)}", "danger")
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/manage_holidays.html',
                           holidays=holidays,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/delete_holiday/<id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def delete_holiday(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('manage_holidays'))
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM company_holidays WHERE id = %s", (id,))
        conn.commit()
        flash('Libur berhasil dihapus.', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR delete_holiday: {e}")
        flash(f"Gagal menghapus libur: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('manage_holidays'))

@app.route('/annual_leave_management')
@login_required
@role_required(['admin', 'hrd'])
def annual_leave_management():
    conn = get_mysql_connection()
    leave_applications = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Fetch placement_city as well
            cursor.execute("""
                SELECT la.*, e.name AS employee_name, e.nik AS employee_nik, e.placement_city AS employee_placement_city
                FROM leave_applications la
                JOIN employees e ON la.employee_id = e.id
                WHERE la.leave_type = 'Cuti Tahunan'
                ORDER BY la.created_at DESC
            """)
            leave_applications = cursor.fetchall()
            for app in leave_applications:
                app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
                app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
        except Error as e:
            print(f"ERROR annual_leave_management: {e}")
            flash('Terjadi kesalahan saat memuat data cuti tahunan.', 'danger')
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/annual_leave_management.html',
                           leave_applications=leave_applications,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_leave_status/<leave_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd', 'manager'])
def update_leave_status(leave_id):
    new_status = request.form['status']
    current_user_role = g.user.get('role')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM leave_applications WHERE id = %s", (leave_id,))
        leave_app = cursor.fetchone()

        if not leave_app:
            flash('Aplikasi cuti tidak ditemukan.', 'danger')
            return redirect(url_for('index'))

        # Logika untuk pembaruan status berdasarkan peran
        if current_user_role == 'manager':
            if new_status not in ['approved_by_manager', 'rejected_by_manager']:
                flash('Manajer hanya dapat menyetujui atau menolak pengajuan.', 'danger')
                return redirect(url_for('manager_approvals'))

            # Perbarui manager_status
            cursor.execute("UPDATE leave_applications SET manager_status = %s, updated_at = NOW() WHERE id = %s", (new_status, leave_id))
            flash(f'Status pengajuan cuti berhasil diperbarui oleh Manajer menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manager_approvals'))

        elif current_user_role in ['admin', 'hrd']:
            if new_status not in ['pending', 'confirmed', 'rejected']:
                flash('Status yang dipilih tidak valid.', 'danger')
                return redirect(url_for('annual_leave_management'))

            # Jika status diubah menjadi 'confirmed', kurangi saldo cuti
            if new_status == 'confirmed' and leave_app['hrd_status'] != 'confirmed':
                employee_id = leave_app['employee_id']
                leave_type = leave_app['leave_type']
                leave_days = leave_app['leave_days']

                if leave_type == 'Cuti Tahunan':
                    cursor.execute("UPDATE employees SET annual_leave_balance = annual_leave_balance - %s WHERE id = %s", (leave_days, employee_id))
                    flash(f'Saldo cuti tahunan karyawan berhasil dikurangi {leave_days} hari.', 'info')
                elif leave_type == 'Cuti Roster':
                    cursor.execute("UPDATE employees SET roster_leave_balance = roster_leave_balance - %s WHERE id = %s", (leave_days, employee_id))
                    flash(f'Saldo cuti roster karyawan berhasil dikurangi {leave_days} hari.', 'info')

            # Jika status diubah dari 'confirmed' ke yang lain, kembalikan saldo cuti (jika sebelumnya sudah dikurangi)
            if leave_app['hrd_status'] == 'confirmed' and new_status != 'confirmed':
                employee_id = leave_app['employee_id']
                leave_type = leave_app['leave_type']
                leave_days = leave_app['leave_days']

                if leave_type == 'Cuti Tahunan':
                    cursor.execute("UPDATE employees SET annual_leave_balance = annual_leave_balance + %s WHERE id = %s", (leave_days, employee_id))
                    flash(f'Saldo cuti tahunan karyawan berhasil dikembalikan {leave_days} hari.', 'info')
                elif leave_type == 'Cuti Roster':
                    cursor.execute("UPDATE employees SET roster_leave_balance = roster_leave_balance + %s WHERE id = %s", (leave_days, employee_id))
                    flash(f'Saldo cuti roster karyawan berhasil dikembalikan {leave_days} hari.', 'info')

            cursor.execute("UPDATE leave_applications SET hrd_status = %s, updated_at = NOW() WHERE id = %s", (new_status, leave_id))
            flash(f'Status pengajuan cuti berhasil diperbarui oleh HRD/Admin menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('annual_leave_management'))

        else:
            flash('Anda tidak memiliki izin untuk mengubah status pengajuan ini.', 'danger')
            return redirect(url_for('index'))

    except Error as e:
        conn.rollback()
        print(f"ERROR update_leave_status: {e}")
        flash(f"Gagal memperbarui status cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    if current_user_role == 'manager':
        return redirect(url_for('manager_approvals'))
    else:
        return redirect(url_for('index'))

@app.route('/roster_leave_management')
@login_required
@role_required(['admin', 'hrd'])
def roster_leave_management():
    conn = get_mysql_connection()
    leave_applications = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Fetch placement_city as well
            cursor.execute("""
                SELECT la.*, e.name AS employee_name, e.nik AS employee_nik, e.placement_city AS employee_placement_city
                FROM leave_applications la
                JOIN employees e ON la.employee_id = e.id
                WHERE la.leave_type = 'Cuti Roster'
                ORDER BY la.created_at DESC
            """)
            leave_applications = cursor.fetchall()
            for app in leave_applications:
                app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
                app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
        except Error as e:
            print(f"ERROR roster_leave_management: {e}")
            flash('Terjadi kesalahan saat memuat data cuti roster.', 'danger')
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/roster_leave_management.html',
                           leave_applications=leave_applications,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/manage_izin')
@login_required
@role_required(['admin', 'hrd'])
def manage_izin():
    conn = get_mysql_connection()
    izin_applications = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT ia.*, e.name AS employee_name, e.nik AS employee_nik
                FROM izin_applications ia
                JOIN employees e ON ia.employee_id = e.id
                ORDER BY ia.created_at DESC
            """)
            izin_applications = cursor.fetchall()
            for app in izin_applications:
                app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
                app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
        except Error as e:
            print(f"ERROR manage_izin: {e}")
            flash('Terjadi kesalahan saat memuat data izin karyawan.', 'danger')
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/manage_izin.html',
                           izin_applications=izin_applications,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_izin_status/<izin_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd', 'manager'])
def update_izin_status(izin_id):
    new_status = request.form['status']
    current_user_role = g.user.get('role')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM izin_applications WHERE id = %s", (izin_id,))
        izin_app = cursor.fetchone()

        if not izin_app:
            flash('Aplikasi izin tidak ditemukan.', 'danger')
            return redirect(url_for('index'))

        if current_user_role == 'manager':
            if new_status not in ['approved_by_manager', 'rejected_by_manager']:
                flash('Manajer hanya dapat menyetujui atau menolak pengajuan.', 'danger')
                return redirect(url_for('manager_approvals'))
            cursor.execute("UPDATE izin_applications SET manager_status = %s, updated_at = NOW() WHERE id = %s", (new_status, izin_id))
            flash(f'Status pengajuan izin berhasil diperbarui oleh Manajer menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manager_approvals'))

        elif current_user_role in ['admin', 'hrd']:
            if new_status not in ['pending', 'confirmed', 'rejected']:
                flash('Status yang dipilih tidak valid.', 'danger')
                return redirect(url_for('manage_izin'))
            cursor.execute("UPDATE izin_applications SET hrd_status = %s, updated_at = NOW() WHERE id = %s", (new_status, izin_id))
            flash(f'Status pengajuan izin berhasil diperbarui oleh HRD/Admin menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manage_izin'))
        else:
            flash('Anda tidak memiliki izin untuk mengubah status pengajuan ini.', 'danger')
            return redirect(url_for('index'))

    except Error as e:
        conn.rollback()
        print(f"ERROR update_izin_status: {e}")
        flash(f"Gagal memperbarui status izin: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    if current_user_role == 'manager':
        return redirect(url_for('manager_approvals'))
    else:
        return redirect(url_for('index'))

@app.route('/manage_sppd')
@login_required
@role_required(['admin', 'hrd'])
def manage_sppd():
    conn = get_mysql_connection()
    sppd_applications = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT sa.*, e.name AS employee_name, e.nik AS employee_nik
                FROM sppd_applications sa
                JOIN employees e ON sa.employee_id = e.id
                ORDER BY sa.created_at DESC
            """)
            sppd_applications = cursor.fetchall()
            for app in sppd_applications:
                app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
                app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
        except Error as e:
            print(f"ERROR manage_sppd: {e}")
            flash('Terjadi kesalahan saat memuat data SPPD.', 'danger')
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/manage_sppd.html',
                           sppd_applications=sppd_applications,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_sppd_status/<sppd_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd', 'manager'])
def update_sppd_status(sppd_id):
    new_status = request.form['status']
    current_user_role = g.user.get('role')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM sppd_applications WHERE id = %s", (sppd_id,))
        sppd_app = cursor.fetchone()

        if not sppd_app:
            flash('Aplikasi SPPD tidak ditemukan.', 'danger')
            return redirect(url_for('index'))

        if current_user_role == 'manager':
            if new_status not in ['approved_by_manager', 'rejected_by_manager']:
                flash('Manajer hanya dapat menyetujui atau menolak pengajuan.', 'danger')
                return redirect(url_for('manager_approvals'))
            cursor.execute("UPDATE sppd_applications SET manager_status = %s, updated_at = NOW() WHERE id = %s", (new_status, sppd_id))
            flash(f'Status pengajuan SPPD berhasil diperbarui oleh Manajer menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manager_approvals'))

        elif current_user_role in ['admin', 'hrd']:
            if new_status not in ['pending', 'confirmed', 'rejected']:
                flash('Status yang dipilih tidak valid.', 'danger')
                return redirect(url_for('manage_sppd'))
            cursor.execute("UPDATE sppd_applications SET hrd_status = %s, updated_at = NOW() WHERE id = %s", (new_status, sppd_id))
            flash(f'Status pengajuan SPPD berhasil diperbarui oleh HRD/Admin menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manage_sppd'))
        else:
            flash('Anda tidak memiliki izin untuk mengubah status pengajuan ini.', 'danger')
            return redirect(url_for('index'))

    except Error as e:
        conn.rollback()
        print(f"ERROR update_sppd_status: {e}")
        flash(f"Gagal memperbarui status SPPD: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    if current_user_role == 'manager':
        return redirect(url_for('manager_approvals'))
    else:
        return redirect(url_for('index'))

@app.route('/manage_lembur')
@login_required
@role_required(['admin', 'hrd'])
def manage_lembur():
    conn = get_mysql_connection()
    lembur_applications = []
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT la.*, e.name AS employee_name, e.nik AS employee_nik
                FROM lembur_applications la
                JOIN employees e ON la.employee_id = e.id
                ORDER BY la.created_at DESC
            """)
            lembur_applications = cursor.fetchall()
            for app in lembur_applications:
                app['date_formatted'] = app['date'].strftime('%d %b %Y') if app['date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
        except Error as e:
            print(f"ERROR manage_lembur: {e}")
            flash('Terjadi kesalahan saat memuat data lembur karyawan.', 'danger')
        finally:
            if conn:
                conn.close()
    return render_template(f'{g.user["role"]}/manage_lembur.html',
                           lembur_applications=lembur_applications,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_lembur_status/<lembur_id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd', 'manager'])
def update_lembur_status(lembur_id):
    new_status = request.form['status']
    current_user_role = g.user.get('role')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM lembur_applications WHERE id = %s", (lembur_id,))
        lembur_app = cursor.fetchone()

        if not lembur_app:
            flash('Aplikasi lembur tidak ditemukan.', 'danger')
            return redirect(url_for('index'))

        if current_user_role == 'manager':
            if new_status not in ['approved_by_manager', 'rejected_by_manager']:
                flash('Manajer hanya dapat menyetujui atau menolak pengajuan.', 'danger')
                return redirect(url_for('manager_approvals'))
            cursor.execute("UPDATE lembur_applications SET manager_status = %s, updated_at = NOW() WHERE id = %s", (new_status, lembur_id))
            flash(f'Status pengajuan lembur berhasil diperbarui oleh Manajer menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manager_approvals'))

        elif current_user_role in ['admin', 'hrd']:
            if new_status not in ['pending', 'confirmed', 'rejected']:
                flash('Status yang dipilih tidak valid.', 'danger')
                return redirect(url_for('manage_lembur'))
            cursor.execute("UPDATE lembur_applications SET hrd_status = %s, updated_at = NOW() WHERE id = %s", (new_status, lembur_id))
            flash(f'Status pengajuan lembur berhasil diperbarui oleh HRD/Admin menjadi {new_status}.', 'success')
            conn.commit()
            return redirect(url_for('manage_lembur'))
        else:
            flash('Anda tidak memiliki izin untuk mengubah status pengajuan ini.', 'danger')
            return redirect(url_for('index'))

    except Error as e:
        conn.rollback()
        print(f"ERROR update_lembur_status: {e}")
        flash(f"Gagal memperbarui status lembur: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    if current_user_role == 'manager':
        return redirect(url_for('manager_approvals'))
    else:
        return redirect(url_for('index'))

# ------------------------------------------------------------------------------ #
# --- Rute manager approvals ----
# ------------------------------------------------------------------------------ #
# Rute Manager Approvals
@app.route('/manager_approvals')
@login_required
@role_required(['admin', 'manager'])
def manager_approvals():
    user_id = session.get('user_id')
    conn = get_mysql_connection()
    pending_leaves = []
    pending_izin = []
    pending_sppd = []
    pending_lembur = []

    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            # Ambil karyawan yang dikelola oleh manajer ini
            managed_employees_ids = []
            if g.user.get('role') == 'manager':
                # Diperbaiki: Ambil karyawan yang melapor ke employee_id manajer yang sedang login
                cursor.execute("SELECT employee_id FROM users WHERE id = %s", (user_id,))
                manager_employee_id_row = cursor.fetchone()
                if manager_employee_id_row and manager_employee_id_row['employee_id']:
                    manager_employee_id = manager_employee_id_row['employee_id']
                    cursor.execute("SELECT id FROM employees WHERE manager_id = %s", (manager_employee_id,))
                    managed_employees_ids = [row['id'] for row in cursor.fetchall()]

            # Jika admin, ambil semua yang tertunda
            if g.user.get('role') == 'admin':
                # Ambil semua aplikasi cuti yang tertunda
                cursor.execute("""
                    SELECT la.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM leave_applications la
                    JOIN employees e ON la.employee_id = e.id
                    WHERE la.manager_status = 'pending'
                    ORDER BY la.created_at ASC
                """)
                pending_leaves = cursor.fetchall()

                # Ambil semua aplikasi izin yang tertunda
                cursor.execute("""
                    SELECT ia.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM izin_applications ia
                    JOIN employees e ON ia.employee_id = e.id
                    WHERE ia.manager_status = 'pending'
                    ORDER BY ia.created_at ASC
                """)
                pending_izin = cursor.fetchall()

                # Ambil semua aplikasi sppd yang tertunda
                cursor.execute("""
                    SELECT sa.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM sppd_applications sa
                    JOIN employees e ON sa.employee_id = e.id
                    WHERE sa.manager_status = 'pending'
                    ORDER BY sa.created_at ASC
                """)
                pending_sppd = cursor.fetchall()

                # Ambil semua aplikasi lembur yang tertunda
                cursor.execute("""
                    SELECT la.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM lembur_applications la
                    JOIN employees e ON la.employee_id = e.id
                    WHERE la.manager_status = 'pending'
                    ORDER BY la.created_at ASC
                """)
                pending_lembur = cursor.fetchall()

            elif g.user.get('role') == 'manager' and managed_employees_ids:
                # Ambil aplikasi cuti yang tertunda untuk karyawan yang dikelola
                placeholders = ','.join(['%s'] * len(managed_employees_ids))
                cursor.execute(f"""
                    SELECT la.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM leave_applications la
                    JOIN employees e ON la.employee_id = e.id
                    WHERE la.employee_id IN ({placeholders}) AND la.manager_status = 'pending'
                    ORDER BY la.created_at ASC
                """, tuple(managed_employees_ids))
                pending_leaves = cursor.fetchall()

                # Ambil aplikasi izin yang tertunda untuk karyawan yang dikelola
                cursor.execute(f"""
                    SELECT ia.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM izin_applications ia
                    JOIN employees e ON ia.employee_id = e.id
                    WHERE ia.employee_id IN ({placeholders}) AND ia.manager_status = 'pending'
                    ORDER BY ia.created_at ASC
                """, tuple(managed_employees_ids))
                pending_izin = cursor.fetchall()

                # Ambil aplikasi sppd yang tertunda untuk karyawan yang dikelola
                cursor.execute(f"""
                    SELECT sa.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM sppd_applications sa
                    JOIN employees e ON sa.employee_id = e.id
                    WHERE sa.employee_id IN ({placeholders}) AND sa.manager_status = 'pending'
                    ORDER BY sa.created_at ASC
                """, tuple(managed_employees_ids))
                pending_sppd = cursor.fetchall()

                # Ambil aplikasi lembur yang tertunda untuk karyawan yang dikelola
                cursor.execute(f"""
                    SELECT la.*, e.name AS employee_name, e.nik AS employee_nik
                    FROM lembur_applications la
                    JOIN employees e ON la.employee_id = e.id
                    WHERE la.employee_id IN ({placeholders}) AND la.manager_status = 'pending'
                    ORDER BY la.created_at ASC
                """, tuple(managed_employees_ids))
                pending_lembur = cursor.fetchall()

            # Format tanggal untuk ditampilkan
            for app_list in [pending_leaves, pending_izin, pending_sppd, pending_lembur]:
                for app in app_list:
                    if app.get('start_date'):
                        app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y')
                    if app.get('end_date'):
                        app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y')
                    if app.get('date'): # Untuk lembur
                        app['date_formatted'] = app['date'].strftime('%d %b %Y')
                    if app.get('created_at'):
                        app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M')

        except Error as e:
            print(f"ERROR manager_approvals: {e}")
            flash('Terjadi kesalahan saat memuat persetujuan manajer.', 'danger')
        finally:
            if conn:
                conn.close()

    return render_template(f'{g.user["role"]}/manager_approvals.html',
                           pending_leaves=pending_leaves,
                           pending_izin=pending_izin,
                           pending_sppd=pending_sppd,
                           pending_lembur=pending_lembur,
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())


# ------------------------------------------------------------------------------ #
# --- Rute managemen kontrak ----
# ------------------------------------------------------------------------------ #
@app.route('/contract_management')
@login_required
@role_required(['admin', 'hrd', 'manager'])
def contract_management():
    conn = get_mysql_connection()
    pkwtt_employees = []
    pkwt_employees = []

    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT id, nik, name, jabatan, hire_date, employment_type, contract_start_date, contract_end_date, contract_duration_months, contract_renewal_count FROM employees ORDER BY name ASC")
            all_contract_employees = cursor.fetchall()

            for emp in all_contract_employees:
                # Format dates for display
                emp['hire_date_formatted'] = emp['hire_date'].strftime('%d %b %Y') if emp['hire_date'] else 'N/A'
                emp['contract_start_date_formatted'] = emp['contract_start_date'].strftime('%d %b %Y') if emp['contract_start_date'] else 'N/A'
                emp['contract_end_date_formatted'] = emp['contract_end_date'].strftime('%d %b %Y') if emp['contract_end_date'] else 'N/A'

                # Determine contract status
                if emp['employment_type'] == 'PKWTT':
                    emp['contract_status'] = 'Permanen'
                    pkwtt_employees.append(emp)
                elif emp['employment_type'] == 'PKWT':
                    if emp['contract_end_date']:
                        remaining_days = (emp['contract_end_date'] - date.today()).days
                        if remaining_days <= 30 and remaining_days >= 0:
                            emp['contract_status'] = f'Akan Berakhir ({remaining_days} hari)'
                        elif remaining_days < 0:
                            emp['contract_status'] = 'Berakhir'
                        else:
                            emp['contract_status'] = 'Aktif'
                    else:
                        emp['contract_status'] = 'Tidak Ada Tanggal Akhir Kontrak' # Should not happen for PKWT
                    pkwt_employees.append(emp)
                else:
                    emp['contract_status'] = 'Tidak Diketahui' # Handle other employment types if any

        except Error as e:
            print(f"ERROR contract_management: {e}")
            flash(f"Gagal memuat data kontrak: {e}", "danger")
        finally:
            if conn:
                conn.close()

    return render_template(f'{g.user["role"]}/contract_management.html',
                           pkwtt_employees=pkwtt_employees, # Pass PKWTT employees
                           pkwt_employees=pkwt_employees,   # Pass PKWT employees
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())


# ------------------------------------------------------------------------------ #
# --- Rute track record ----
# ------------------------------------------------------------------------------ #
@app.route('/track_record')
@login_required
@role_required(['admin', 'hrd', 'manager'])
def track_record():
    return render_template(f'{g.user["role"]}/track_record.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())


# ------------------------------------------------------------------------------ #
# --- Rute pengajuan perubahan data ----
# ------------------------------------------------------------------------------ #
@app.route('/pengajuan_perubahan_data')
@login_required
@role_required(['karyawan']) # Hanya karyawan yang bisa mengajukan perubahan data
def pengajuan_perubahan_data():
    return render_template('karyawan/pengajuan_perubahan_data.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())


# ------------------------------------------------------------------------------ #
# --- Rute pengajuan cuti ----
# ------------------------------------------------------------------------------ #
# Rute untuk halaman pengajuan cuti karyawan
@app.route('/pengajuan_cuti')
@login_required
@role_required(['karyawan'])
def pengajuan_cuti():
    user_id = session.get('user_id')
    employee_id = None
    annual_leave_balance = 0
    roster_leave_balance = 0 # Saldo roster tidak lagi digunakan, tapi tetap diinisialisasi
    employee_placement_city_raw = ''
    roster_leave_info = {} # NEW: Inisialisasi sebagai dictionary kosong
    my_leave_applications = []
    my_roster_leave_history = [] # Untuk riwayat cuti roster yang sudah diambil
    all_employees_for_replacement = [] # Untuk dropdown karyawan pengganti

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('karyawan_dashboard'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Ambil employee_id dari user yang login
        cursor.execute("SELECT employee_id FROM users WHERE id = %s", (user_id,))
        user_employee_id_result = cursor.fetchone()
        employee_id = user_employee_id_result['employee_id'] if user_employee_id_result else None

        if employee_id:
            # Ambil saldo cuti dari tabel employees
            cursor.execute("SELECT name, annual_leave_balance, roster_leave_balance, placement_city, hire_date, jabatan, golongan FROM employees WHERE id = %s", (employee_id,))
            employee_data = cursor.fetchone()
            if employee_data:
                annual_leave_balance = employee_data.get('annual_leave_balance', 0)
                roster_leave_balance = employee_data.get('roster_leave_balance', 0)
                employee_placement_city_raw = employee_data.get('placement_city', '')
                employee_placement_city_lower = employee_placement_city_raw.lower() # NEW: Ambil versi lowercase

                # NEW: Hanya hitung informasi cuti roster jika karyawan di Site Bentawak
                if employee_placement_city_lower == 'site bentawak':
                    roster_leave_info = calculate_roster_leave_info(
                        employee_data.get('hire_date'),
                        employee_data.get('jabatan'),
                        employee_data.get('golongan')
                    )
                else:
                    # Jika tidak di Site Bentawak, pastikan roster_leave_info kosong atau tidak eligible
                    roster_leave_info = {
                        'eligible': False,
                        'rule': 'Tidak berlaku untuk lokasi penempatan ini.',
                        'leave_duration_days': 0,
                        'work_cycle_weeks': 0,
                        'current_cycle_progress_weeks': 0,
                        'next_scheduled_leave_info': None,
                        'upcoming_scheduled_leaves': []
                    }
            else:
                flash('Data karyawan tidak ditemukan.', 'danger')
                return redirect(url_for('karyawan_dashboard'))

            # Ambil riwayat pengajuan cuti karyawan
            cursor.execute("""
                SELECT la.id, la.leave_type, la.start_date, la.end_date, la.leave_days, la.reason,
                       la.manager_status, la.hrd_status, la.site_manager_status, la.created_at,
                       e_sub.name AS substitute_employee_name
                FROM leave_applications la
                LEFT JOIN employees e_sub ON la.replacing_employee_id = e_sub.id
                WHERE la.employee_id = %s
                ORDER BY la.created_at DESC
            """, (employee_id,))
            raw_applications = cursor.fetchall()
            for app in raw_applications:
                app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
                app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
                app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
                my_leave_applications.append(app)

            # Ambil riwayat cuti roster yang sudah dikonfirmasi dan di-acknowledge
            if employee_placement_city_lower == 'site bentawak': # NEW: Hanya ambil riwayat roster jika di Site Bentawak
                cursor.execute("""
                    SELECT la.id, la.leave_type, la.start_date, la.end_date, la.leave_days, la.reason
                    FROM leave_applications la
                    WHERE la.employee_id = %s AND la.leave_type IN ('Cuti Roster', 'Cuti Kombinasi') AND la.hrd_status = 'confirmed' AND la.site_manager_status = 'acknowledged'
                    ORDER BY la.start_date DESC
                """, (employee_id,))
                raw_roster_history = cursor.fetchall()
                for rh in raw_roster_history:
                    rh['start_date_formatted'] = rh['start_date'].strftime('%d %b %Y') if rh['start_date'] else 'N/A'
                    rh['end_date_formatted'] = rh['end_date'].strftime('%d %b %Y') if rh['end_date'] else 'N/A'
                    my_roster_leave_history.append(rh)

            # Ambil semua karyawan untuk dropdown pengganti
            cursor.execute("SELECT id, name FROM employees WHERE id != %s ORDER BY name ASC", (employee_id,))
            all_employees_for_replacement = cursor.fetchall()

        else:
            flash('Akun pengguna Anda belum terhubung dengan data karyawan.', 'warning')

    except Error as e:
        print(f"ERROR pengajuan_cuti: {e}")
        flash(f"Gagal memuat halaman pengajuan cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template('karyawan/pengajuan_cuti.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           employee_id=employee_id,
                           annual_leave_balance=annual_leave_balance,
                           roster_leave_balance=roster_leave_balance,
                           employee_placement_city_raw=employee_placement_city_raw,
                           roster_leave_info=roster_leave_info,
                           my_leave_applications=my_leave_applications,
                           my_roster_leave_history=my_roster_leave_history,
                           all_employees_for_replacement=all_employees_for_replacement,
                           css_version=css_version,
                           now=datetime.now())

# Rute untuk memproses pengajuan cuti
@app.route('/submit_pengajuan_cuti', methods=['POST'])
@login_required
@role_required(['karyawan']) # Hanya karyawan yang bisa mengajukan cuti
def submit_pengajuan_cuti():
    employee_id = request.form['employee_id']
    leave_category_selection = request.form.get('leave_category_selection') # 'annual', 'roster', 'combined'
    start_date_str = request.form['start_date']
    reason = request.form['reason']
    contact_phone_during_leave = request.form.get('contact_phone_during_leave', '').strip()
    replacing_employee_id = request.form.get('replacing_employee_id')
    if replacing_employee_id == '': # Jika tidak dipilih, set ke None
        replacing_employee_id = None

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('pengajuan_cuti'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Dapatkan nama karyawan, saldo cuti saat ini, placement_city, jabatan, golongan, dan yang terpenting:
        # division_id karyawan dan user_id dari Kepala Divisi terkait
        cursor.execute("""
            SELECT
                e.name, e.annual_leave_balance, e.placement_city,
                e.hire_date, e.jabatan, e.golongan,
                d.head_employee_id AS division_head_employee_id,
                dhu.id AS division_head_user_id
            FROM employees e
            LEFT JOIN divisions d ON e.division_id = d.id
            LEFT JOIN employees dh ON d.head_employee_id = dh.id
            LEFT JOIN users dhu ON dh.id = dhu.employee_id
            WHERE e.id = %s
        """, (employee_id,))
        employee_info = cursor.fetchone()

        if not employee_info:
            flash('Data karyawan tidak ditemukan. Tidak dapat mengajukan cuti.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        employee_name = employee_info['name']
        employee_placement_city_raw = employee_info['placement_city'] # Simpan raw placement_city untuk dikirim ke template
        employee_placement_city_lower = employee_placement_city_raw.lower() if employee_placement_city_raw is not None else ""
        current_annual_balance = employee_info['annual_leave_balance']
        applicant_jabatan = employee_info['jabatan'].lower() if employee_info['jabatan'] else '' # Jabatan pemohon

        # Ambil riwayat cuti roster yang sudah dikonfirmasi dan di-acknowledge untuk validasi
        my_roster_leave_history = []
        cursor.execute("""
            SELECT la.id, la.leave_type, la.start_date, la.end_date, la.leave_days, la.reason,
                   la.hrd_status, la.site_manager_status
            FROM leave_applications la
            WHERE la.employee_id = %s AND la.leave_type IN ('Cuti Roster', 'Cuti Kombinasi') AND la.hrd_status = 'confirmed' AND la.site_manager_status = 'acknowledged'
            ORDER BY la.start_date ASC
        """, (employee_id,))
        my_roster_leave_history = cursor.fetchall()


        # --- LOGIKA PENENTUAN MANAGER_ID DAN STATUS AWAL ---
        manager_id_for_leave_app = None
        manager_status_initial = 'not_required'
        site_manager_status_initial = 'not_required' # Default untuk Cuti Tahunan

        if leave_category_selection == 'annual':
            # Cuti Tahunan: Hanya butuh persetujuan Kepala Departemen
            manager_id_for_leave_app = employee_info.get('division_head_user_id')
            if not manager_id_for_leave_app:
                flash('Kepala Departemen untuk divisi Anda belum ditentukan atau tidak memiliki akun pengguna. Tidak dapat mengajukan cuti.', 'danger')
                return redirect(url_for('pengajuan_cuti'))
            manager_status_initial = 'pending'
            site_manager_status_initial = 'not_required' # Tegaskan tidak diperlukan

        elif leave_category_selection == 'roster' or leave_category_selection == 'combined':
            # Cuti Roster/Kombinasi: Butuh persetujuan Kepala Departemen DAN acknowledgment Site Manager
            manager_id_for_leave_app = employee_info.get('division_head_user_id')
            if not manager_id_for_leave_app:
                flash('Kepala Departemen untuk divisi Anda belum ditentukan atau tidak memiliki akun pengguna. Tidak dapat mengajukan cuti.', 'danger')
                return redirect(url_for('pengajuan_cuti'))
            manager_status_initial = 'pending'
            site_manager_status_initial = 'pending' # Perlu acknowledgment Site Manager

        # Validasi umum untuk manager_id_for_leave_app jika diperlukan (sudah ada di atas)
        # if manager_id_for_leave_app is None and manager_status_initial == 'pending':
        #     flash('Atasan langsung Anda belum ditentukan atau tidak memiliki akun pengguna. Tidak dapat mengajukan cuti.', 'danger')
        #     return redirect(url_for('pengajuan_cuti'))
        # --- END LOGIKA PENENTUAN MANAGER_ID DAN STATUS AWAL ---


        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = None
        leave_days = 0
        leave_type_db = ""

        # --- LOGIKA UNTUK PERHITUNGAN TANGGAL DAN VALIDASI BERDASARKAN JENIS CUTI ---
        if leave_category_selection == 'annual':
            leave_type_db = 'Cuti Tahunan'
            end_date_str = request.form['end_date']
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            leave_days = (end_date - start_date).days + 1

            # Validasi kelayakan cuti tahunan
            if employee_placement_city_lower not in ANNUAL_LEAVE_CITIES and employee_placement_city_lower not in ROSTER_LEAVE_CITIES: # Termasuk Site Bentawak
                 flash('Anda tidak berhak mengajukan Cuti Tahunan berdasarkan lokasi penempatan Anda.', 'danger')
                 return redirect(url_for('pengajuan_cuti'))
            if leave_days > current_annual_balance:
                flash(f'Saldo cuti tahunan tidak mencukupi. Sisa: {current_annual_balance} hari.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            flash(f'Pengajuan cuti tahunan ({leave_days} hari) berhasil diajukan. Menunggu persetujuan Atasan Langsung dan Konfirmasi HRD.', 'success')

        elif leave_category_selection == 'roster':
            leave_type_db = 'Cuti Roster'
            leave_days = 16
            end_date = start_date + timedelta(days=leave_days - 1)

            if employee_placement_city_lower not in ROSTER_LEAVE_CITIES:
                flash('Anda tidak berhak mengajukan Cuti Roster berdasarkan lokasi penempatan Anda.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            roster_info_for_validation = calculate_roster_leave_info(
                employee_info.get('hire_date'),
                employee_info.get('jabatan'),
                employee_info.get('golongan')
            )

            is_roster_leave_already_taken_for_this_cycle = False
            if roster_info_for_validation.get('next_scheduled_leave_info'):
                scheduled_start = roster_info_for_validation['next_scheduled_leave_info']['start_date']
                scheduled_end = roster_info_for_validation['next_scheduled_leave_info']['end_date']

                if start_date == scheduled_start and end_date == scheduled_end:
                    for historical_leave in my_roster_leave_history:
                        if historical_leave['start_date'] == scheduled_start and \
                           historical_leave['end_date'] == scheduled_end:
                            is_roster_leave_already_taken_for_this_cycle = True
                            break
                elif start_date > scheduled_end:
                    flash('Tanggal mulai cuti roster yang diajukan sudah melewati jadwal cuti roster berikutnya. Silakan ajukan sesuai jadwal atau hubungi HRD.', 'danger')
                    return redirect(url_for('pengajuan_cuti'))
                elif start_date < scheduled_start:
                    flash('Tanggal mulai cuti roster yang diajukan terlalu awal dari jadwal cuti roster berikutnya. Silakan ajukan sesuai jadwal atau hubungi HRD.', 'danger')
                    return redirect(url_for('pengajuan_cuti'))
            else:
                flash('Anda belum berhak mengajukan cuti roster saat ini atau jadwal cuti roster Anda belum tersedia. Silakan hubungi HRD.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            if is_roster_leave_already_taken_for_this_cycle:
                flash('Cuti roster untuk siklus ini sudah diajukan dan dikonfirmasi.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            flash(f'Pengajuan cuti roster ({leave_days} hari) berhasil diajukan. Menunggu persetujuan Atasan Langsung, Konfirmasi HRD, dan Acknowledgment Site Manager.', 'success')

        elif leave_category_selection == 'combined':
            leave_type_db = 'Cuti Kombinasi'
            roster_part_days = 16
            additional_annual_days = int(request.form.get('additional_annual_days', 0))

            leave_days = roster_part_days + additional_annual_days
            end_date = start_date + timedelta(days=leave_days - 1)

            if employee_placement_city_lower not in ROSTER_LEAVE_CITIES:
                flash('Anda tidak berhak mengajukan Cuti Kombinasi (membutuhkan hak roster) berdasarkan lokasi penempatan Anda.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            roster_info_for_validation = calculate_roster_leave_info(
                employee_info.get('hire_date'),
                employee_info.get('jabatan'),
                employee_info.get('golongan')
            )

            is_roster_leave_already_taken_for_this_cycle = False
            if roster_info_for_validation.get('next_scheduled_leave_info'):
                scheduled_start = roster_info_for_validation['next_scheduled_leave_info']['start_date']
                scheduled_end = roster_info_for_validation['next_scheduled_leave_info']['end_date']

                if start_date == scheduled_start and end_date == scheduled_end:
                    for historical_leave in my_roster_leave_history:
                        if (max(historical_leave['start_date'], scheduled_start) <= min(historical_leave['end_date'], scheduled_end)):
                            is_roster_leave_already_taken_for_this_cycle = True
                            break
                elif start_date > scheduled_end:
                    flash('Tanggal mulai cuti kombinasi yang diajukan sudah melewati jadwal cuti roster berikutnya. Silakan ajukan sesuai jadwal atau hubungi HRD.', 'danger')
                    return redirect(url_for('pengajuan_cuti'))
                elif start_date < scheduled_start:
                    flash('Tanggal mulai cuti kombinasi yang diajukan terlalu awal dari jadwal cuti roster berikutnya. Silakan ajukan sesuai jadwal atau hubungi HRD.', 'danger')
                    return redirect(url_for('pengajuan_cuti'))
            else:
                flash('Anda belum berhak mengajukan cuti kombinasi saat ini atau jadwal cuti roster Anda belum tersedia. Silakan hubungi HRD.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            if is_roster_leave_already_taken_for_this_cycle:
                flash('Cuti roster untuk siklus ini sudah diajukan dan dikonfirmasi.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            if additional_annual_days > current_annual_balance:
                flash(f'Saldo cuti tahunan tidak mencukupi untuk bagian tambahan. Sisa: {current_annual_balance} hari.', 'danger')
                return redirect(url_for('pengajuan_cuti'))

            flash(f'Pengajuan cuti kombinasi ({leave_days} hari) berhasil diajukan. Menunggu persetujuan Atasan Langsung, Konfirmasi HRD, dan Acknowledgment Site Manager.', 'success')

        else:
            flash('Pilihan jenis cuti tidak valid.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        if end_date < start_date:
            flash('Tanggal akhir cuti tidak boleh sebelum tanggal mulai cuti.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        application_id = str(uuid.uuid4())

        cursor.execute("""
            INSERT INTO leave_applications (
                id, employee_id, employee_name, leave_type, start_date, end_date, leave_days,
                reason, manager_id, manager_status, hrd_status, site_manager_status, created_at, updated_at,
                contact_phone_during_leave, replacing_employee_id
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW(), %s, %s)
        """, (
            application_id, employee_id, employee_name, leave_type_db, start_date, end_date,
            leave_days, reason, manager_id_for_leave_app, manager_status_initial, 'pending', site_manager_status_initial,
            contact_phone_during_leave, replacing_employee_id
        ))
        conn.commit()

        return redirect(url_for('pengajuan_cuti'))

    except ValueError:
        flash('Format tanggal tidak valid. Gunakan YYYY-MM-DD.', 'danger')
    except Error as e:
        conn.rollback()
        print(f"Gagal mengajukan cuti: {e}")
        flash(f"Gagal mengajukan cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('pengajuan_cuti'))

# Rute untuk detail pengajuan CUTI
@app.route('/leave_detail/<application_id>')
@login_required
@role_required(['karyawan', 'manager', 'hrd', 'site_manager']) # Semua peran bisa melihat detail cuti
def leave_detail(application_id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        if g.user and g.user.get('role'):
            return redirect(url_for(f'{g.user["role"]}_dashboard'))
        else:
            return redirect(url_for('login'))

    leave_app_data = None
    employee_data = None
    manager_data = None
    hrd_data = None
    site_manager_data = None
    substitute_employee_data = None
    annual_leave_taken_before_this = 0
    annual_leave_to_be_taken_in_this_app = 0
    remaining_annual_leave = 0

    try:
        cursor = conn.cursor(dictionary=True)

        # 1. Ambil detail pengajuan cuti
        cursor.execute("""
            SELECT
                la.id, la.employee_id, la.employee_name, la.leave_type, la.start_date, la.end_date,
                la.leave_days, la.reason, la.manager_id, la.manager_status, la.hrd_status,
                la.site_manager_status, la.created_at, la.contact_phone_during_leave, la.replacing_employee_id
            FROM leave_applications la
            WHERE la.id = %s
        """, (application_id,))
        leave_app_data = cursor.fetchone()

        if not leave_app_data:
            flash('Pengajuan cuti tidak ditemukan.', 'danger')
            if g.user and g.user.get('role'):
                return redirect(url_for(f'{g.user["role"]}_dashboard'))
            else:
                return redirect(url_for('login'))

        # Debugging: Tampilkan data kunci untuk pemeriksaan akses
        print(f"DEBUG ACCESS: User Role: {session.get('role')}")
        print(f"DEBUG ACCESS: Current User Employee ID (from session): {session.get('employee_id')}")
        print(f"DEBUG ACCESS: Leave App Employee ID: {leave_app_data['employee_id']}")
        print(f"DEBUG ACCESS: Leave App Type: {leave_app_data['leave_type']}")

        current_user_employee_id = session.get('employee_id')
        current_user_role = session.get('role')

        # Logic to restrict access to leave details
        can_access = False
        if current_user_role == 'admin' or current_user_role == 'hrd': # Admin dan HRD bisa melihat semua
            can_access = True
            print("DEBUG ACCESS: Access granted: Admin or HRD.")
        elif current_user_role == 'karyawan' and str(leave_app_data['employee_id']) == str(current_user_employee_id):
            can_access = True
            print("DEBUG ACCESS: Access granted: Karyawan viewing own leave.")
        elif current_user_role == 'manager':
            # Cek apakah karyawan yang mengajukan adalah bawahan dari manager yang login
            cursor.execute("SELECT id FROM employees WHERE division_id = (SELECT division_id FROM employees WHERE id = %s) AND id = %s",
                           (current_user_employee_id, leave_app_data['employee_id']))
            if cursor.fetchone():
                can_access = True
                print("DEBUG ACCESS: Access granted: Manager viewing subordinate's leave.")
            else:
                print("DEBUG ACCESS: Access denied: Manager, but not subordinate's leave.")
        elif current_user_role == 'site_manager':
            # Cek apakah karyawan yang mengajukan berada di site yang sama dengan site manager yang login
            cursor.execute("SELECT placement_city FROM employees WHERE id = %s", (leave_app_data['employee_id'],))
            app_employee_city_data = cursor.fetchone()
            app_employee_city = app_employee_city_data['placement_city'].lower() if app_employee_city_data else None

            cursor.execute("SELECT placement_city FROM employees WHERE id = %s", (current_user_employee_id,))
            site_manager_city_data = cursor.fetchone()
            site_manager_city = site_manager_city_data['placement_city'].lower() if site_manager_city_data else None

            if app_employee_city and site_manager_city and site_manager_city == app_employee_city:
                can_access = True
                print("DEBUG ACCESS: Access granted: Site Manager viewing leave in same city.")
            else:
                print(f"DEBUG ACCESS: Access denied: Site Manager. App employee city: {app_employee_city}, SM city: {site_manager_city}")

        if not can_access:
            flash('Anda tidak memiliki izin untuk melihat detail pengajuan cuti ini.', 'danger')
            print("DEBUG ACCESS: Access denied. Redirecting.")
            if g.user and g.user.get('role'):
                return redirect(url_for(f'{g.user["role"]}_dashboard'))
            else:
                return redirect(url_for('login'))

        # 2. Ambil detail karyawan pemohon
        cursor.execute("""
            SELECT e.name, e.jabatan, e.nik, e.hire_date, d.name AS department_name, e.annual_leave_balance, e.placement_city
            FROM employees e
            LEFT JOIN departments d ON e.department_id = d.id
            WHERE e.id = %s
        """, (leave_app_data['employee_id'],))
        employee_data = cursor.fetchone()

        # 3. Ambil detail atasan (manager)
        if leave_app_data['manager_id']:
            cursor.execute("""
                SELECT e.name, e.jabatan
                FROM employees e
                JOIN users u ON e.id = u.employee_id
                WHERE u.id = %s
            """, (leave_app_data['manager_id'],))
            manager_data = cursor.fetchone()

        # 4. Ambil detail HRD (asumsi ada peran 'hrd' di tabel users)
        cursor.execute("""
            SELECT e.name, e.jabatan
            FROM employees e
            JOIN users u ON e.id = u.employee_id
            WHERE u.role = 'hrd' LIMIT 1
        """)
        hrd_data = cursor.fetchone()
        if not hrd_data: # Fallback jika tidak ada HRD yang ditemukan
            hrd_data = {'name': 'HRD Perusahaan', 'jabatan': 'HRD'}

        # 5. Ambil detail Site Manager (jika ada dan relevan)
        if employee_data and employee_data['placement_city'] and employee_data['placement_city'].lower() == 'site bentawak':
            cursor.execute("""
                SELECT e.name, e.jabatan
                FROM employees e
                JOIN users u ON e.id = u.employee_id
                WHERE u.role = 'site_manager' AND e.placement_city = %s LIMIT 1
            """, (employee_data['placement_city'],))
            site_manager_data = cursor.fetchone()
            if not site_manager_data:
                site_manager_data = {'name': 'Site Manager', 'jabatan': 'Site Manager'} # Fallback

        # 6. Ambil detail karyawan pengganti
        if leave_app_data['replacing_employee_id']:
            cursor.execute("SELECT name FROM employees WHERE id = %s", (leave_app_data['replacing_employee_id'],))
            substitute_employee_data = cursor.fetchone()

        # 7. Hitung catatan cuti tahunan
        annual_leave_entitlement = ANNUAL_LEAVE_ENTITLEMENT

        if leave_app_data['leave_type'] == 'Cuti Tahunan':
            annual_leave_to_be_taken_in_this_app = leave_app_data['leave_days']
        elif leave_app_data['leave_type'] == 'Cuti Kombinasi':
            annual_leave_to_be_taken_in_this_app = max(0, leave_app_data['leave_days'] - ROSTER_LEAVE_DURATION_DAYS)
        else:
            annual_leave_to_be_taken_in_this_app = 0

        cursor.execute("""
            SELECT SUM(leave_days) AS total_taken
            FROM leave_applications
            WHERE employee_id = %s
            AND leave_type = 'Cuti Tahunan'
            AND hrd_status = 'confirmed'
            AND end_date < %s
            AND id != %s
        """, (leave_app_data['employee_id'], leave_app_data['start_date'], leave_app_data['id']))
        result = cursor.fetchone()
        annual_leave_taken_before_this = result['total_taken'] if result and result['total_taken'] else 0

        remaining_annual_leave = annual_leave_entitlement - (annual_leave_taken_before_this + annual_leave_to_be_taken_in_this_app)
        remaining_annual_leave = max(0, remaining_annual_leave)

    except Error as e:
        print(f"ERROR leave_detail: {e}")
        flash(f"Gagal memuat detail cuti: {str(e)}", "danger")
        if g.user and g.user.get('role'):
            return redirect(url_for(f'{g.user["role"]}_dashboard'))
        else:
            return redirect(url_for('login'))
    finally:
        if conn:
            conn.close()

    return render_template('karyawan/leave_detail.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           leave_app=leave_app_data,
                           employee=employee_data,
                           manager=manager_data,
                           hrd=hrd_data,
                           site_manager=site_manager_data,
                           substitute_employee=substitute_employee_data,
                           annual_leave_entitlement=annual_leave_entitlement,
                           annual_leave_taken_before_this=annual_leave_taken_before_this,
                           annual_leave_to_be_taken_in_this_app=annual_leave_to_be_taken_in_this_app,
                           remaining_annual_leave=remaining_annual_leave,
                           css_version=css_version,
                           now=datetime.now())

# Rute untuk memperbarui status cuti oleh Manajer
@app.route('/update_leave_status_manager/<application_id>', methods=['POST'])
@login_required
@role_required(['manager'])
def update_leave_status_manager(application_id):
    manager_id = session.get('user_id')
    new_status = request.form['status'] # 'approved_by_manager' or 'rejected_by_manager'

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('leave_approvals'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT manager_id, employee_id, leave_type, leave_days FROM leave_applications WHERE id = %s", (application_id,))
        leave_app = cursor.fetchone()

        if not leave_app or leave_app['manager_id'] != manager_id:
            flash('Anda tidak memiliki izin untuk memperbarui pengajuan cuti ini.', 'danger')
            return redirect(url_for('leave_approvals'))

        cursor.execute("""
            UPDATE leave_applications
            SET manager_status = %s, updated_at = NOW()
            WHERE id = %s
        """, (new_status, application_id))
        conn.commit()

        if new_status == 'approved_by_manager':
            # Pesan flash yang diperbarui
            flash('Pengajuan cuti berhasil disetujui oleh Anda. Selanjutnya akan diproses oleh HRD dan Site Manager.', 'success')
        else:
            flash('Pengajuan cuti berhasil ditolak oleh Anda.', 'info')

    except Error as e:
        conn.rollback()
        print(f"ERROR update_leave_status_manager: {e}")
        flash(f"Gagal memperbarui status cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('leave_approvals'))

# Rute untuk memperbarui status cuti oleh HRD
@app.route('/update_leave_status_hrd/<application_id>', methods=['POST'])
@login_required
@role_required(['hrd'])
def update_leave_status_hrd(application_id):
    hrd_id = session.get('user_id')
    new_status = request.form['status'] # 'confirmed' or 'rejected'

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('leave_confirmations'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT employee_id, leave_type, leave_days, manager_status FROM leave_applications WHERE id = %s", (application_id,))
        leave_app = cursor.fetchone()

        if not leave_app:
            flash('Pengajuan cuti tidak ditemukan.', 'danger')
            return redirect(url_for('leave_confirmations'))

        if leave_app['manager_status'] == 'pending':
            flash('Pengajuan cuti ini belum disetujui oleh manajer.', 'warning')
            return redirect(url_for('leave_confirmations'))
        elif leave_app['manager_status'] == 'rejected_by_manager':
            flash('Pengajuan cuti ini sudah ditolak oleh manajer.', 'warning')
            return redirect(url_for('leave_confirmations'))

        cursor.execute("""
            UPDATE leave_applications
            SET hrd_status = %s, updated_at = NOW()
            WHERE id = %s
        """, (new_status, application_id))
        conn.commit()

        if new_status == 'confirmed':
            # Pesan flash yang diperbarui
            flash('Pengajuan cuti berhasil dikonfirmasi oleh HRD. Menunggu acknowledgment dari Site Manager.', 'success')
        else: # rejected
            flash('Pengajuan cuti berhasil ditolak oleh HRD.', 'info')

    except Error as e:
        conn.rollback()
        print(f"ERROR update_leave_status_hrd: {e}")
        flash(f"Gagal memperbarui status cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('leave_confirmations'))

# NEW ROUTE: Untuk Site Manager meng-acknowledge cuti
@app.route('/acknowledge_leave_site_manager/<application_id>', methods=['POST'])
@login_required
@role_required(['manager']) # Site Manager memiliki role 'manager'
def acknowledge_leave_site_manager(application_id):
    site_manager_user_id = session.get('user_id')

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('site_manager_acknowledgments'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Verifikasi bahwa user yang login adalah Site Manager
        cursor.execute("SELECT e.jabatan FROM users u JOIN employees e ON u.employee_id = e.id WHERE u.id = %s", (site_manager_user_id,))
        site_manager_info = cursor.fetchone()
        if not site_manager_info or "site manager" not in site_manager_info['jabatan'].lower():
            flash('Anda tidak memiliki izin untuk melakukan aksi ini.', 'danger')
            return redirect(url_for('site_manager_acknowledgments'))

        cursor.execute("SELECT employee_id, leave_type, leave_days, manager_status, hrd_status, site_manager_status FROM leave_applications WHERE id = %s", (application_id,))
        leave_app = cursor.fetchone()

        if not leave_app:
            flash('Pengajuan cuti tidak ditemukan.', 'danger')
            return redirect(url_for('site_manager_acknowledgments'))

        if leave_app['hrd_status'] != 'confirmed':
            flash('Pengajuan cuti ini belum dikonfirmasi oleh HRD.', 'warning')
            return redirect(url_for('site_manager_acknowledgments'))

        if leave_app['site_manager_status'] == 'acknowledged':
            flash('Pengajuan cuti ini sudah di-acknowledge oleh Site Manager.', 'info')
            return redirect(url_for('site_manager_acknowledgments'))

        # Perbarui status Site Manager menjadi 'acknowledged'
        cursor.execute("""
            UPDATE leave_applications
            SET site_manager_status = 'acknowledged', updated_at = NOW()
            WHERE id = %s
        """, (application_id,))
        conn.commit()

        # Lakukan pengurangan saldo cuti tahunan di sini jika jenisnya Annual atau Combined
        # Ini adalah tahap terakhir di mana saldo dikurangi
        if leave_app['leave_type'] == 'Cuti Tahunan' or leave_app['leave_type'] == 'Cuti Kombinasi':
            employee_id = leave_app['employee_id']
            leave_days_to_deduct = leave_app['leave_days'] # Total hari cuti

            if leave_app['leave_type'] == 'Cuti Kombinasi':
                additional_annual_days = leave_days_to_deduct - 16 # Asumsi 16 hari roster
                if additional_annual_days < 0:
                    additional_annual_days = 0
                leave_days_to_deduct = additional_annual_days

            if leave_days_to_deduct > 0:
                cursor.execute("SELECT annual_leave_balance FROM employees WHERE id = %s", (employee_id,))
                employee_balance = cursor.fetchone()
                if employee_balance and employee_balance['annual_leave_balance'] >= leave_days_to_deduct:
                    new_annual_balance = employee_balance['annual_leave_balance'] - leave_days_to_deduct
                    cursor.execute("UPDATE employees SET annual_leave_balance = %s WHERE id = %s", (new_annual_balance, employee_id))
                    conn.commit()
                    flash(f"Pengajuan cuti berhasil di-acknowledge dan saldo cuti tahunan karyawan dikurangi {leave_days_to_deduct} hari.", "success")
                else:
                    print(f"WARNING: Saldo cuti tahunan tidak mencukupi saat Site Manager acknowledge untuk {employee_id}. Pengurangan saldo tidak dilakukan.")
                    flash("Peringatan: Saldo cuti tahunan tidak mencukupi saat acknowledgment. Hubungi HRD.", "warning")
            else:
                flash('Pengajuan cuti berhasil di-acknowledge oleh Site Manager.', 'success') # Untuk cuti roster murni
        else:
            flash('Pengajuan cuti berhasil di-acknowledge oleh Site Manager.', 'success') # Untuk cuti roster murni

    except Error as e:
        conn.rollback()
        print(f"ERROR acknowledge_leave_site_manager: {e}")
        flash(f"Gagal meng-acknowledge cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('site_manager_acknowledgments')) # Akan dibuat nanti

# NEW ROUTE: Halaman untuk Site Manager meng-acknowledge cuti
@app.route('/site_manager_acknowledgments')
@login_required
@role_required(['manager']) # Hanya user dengan role 'manager' yang bisa mengakses
def site_manager_acknowledgments():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data['role']

    # Pastikan user yang login adalah Site Manager
    if "site manager" not in current_user_display_jabatan.lower():
        flash('Anda tidak memiliki izin untuk mengakses halaman ini.', 'danger')
        return redirect(url_for('dashboard')) # Atau halaman default lainnya

    applications_for_acknowledgment = []
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template(f'{current_user_role}/site_manager_acknowledgments.html',
                               user=current_user_data,
                               current_user_display_name=current_user_display_name,
                               current_user_display_jabatan=current_user_display_jabatan,
                               applications_for_acknowledgment=applications_for_acknowledgment,
                               css_version=css_version,
                               now=datetime.now())
    try:
        cursor = conn.cursor(dictionary=True)
        # Ambil semua pengajuan cuti yang sudah dikonfirmasi HRD dan menunggu acknowledgment Site Manager
        cursor.execute("""
            SELECT la.id, la.employee_id, la.employee_name, la.leave_type, la.start_date, la.end_date, la.leave_days,
                   la.reason, la.manager_status, la.hrd_status, la.site_manager_status, la.created_at,
                   s.name AS substitute_employee_name,
                   e.jabatan AS employee_jabatan, e.golongan AS employee_golongan, e.placement_city AS employee_placement_city
            FROM leave_applications la
            JOIN employees e ON la.employee_id = e.id
            LEFT JOIN employees s ON la.replacing_employee_id = s.id
            WHERE la.hrd_status = 'confirmed' AND la.site_manager_status = 'pending'
            ORDER BY la.created_at ASC
        """)
        raw_applications = cursor.fetchall()

        for app in raw_applications:
            app['start_date_formatted'] = app['start_date'].strftime('%d %b %Y') if app['start_date'] else 'N/A'
            app['end_date_formatted'] = app['end_date'].strftime('%d %b %Y') if app['end_date'] else 'N/A'
            app['created_at_formatted'] = app['created_at'].strftime('%d %b %Y %H:%M') if app['created_at'] else 'N/A'
            applications_for_acknowledgment.append(app)

    except Error as e:
        print(f"ERROR site_manager_acknowledgments: {e}")
        flash(f"Gagal memuat pengajuan cuti untuk acknowledgment: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/site_manager_acknowledgments.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           applications_for_acknowledgment=applications_for_acknowledgment,
                           css_version=css_version,
                           now=datetime.now())

# RUTE untuk membatalkan cuti
@app.route('/cancel_leave_application/<application_id>', methods=['POST'])
@login_required
@role_required(['karyawan']) # Hanya karyawan yang bisa membatalkan pengajuan mereka sendiri
def cancel_leave_application(application_id):
    user_id = session.get('user_id')
    employee_id = None
    conn = get_mysql_connection()

    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('pengajuan_cuti'))

    try:
        cursor = conn.cursor(dictionary=True)
        # Dapatkan employee_id dari user yang sedang login
        cursor.execute("SELECT employee_id FROM users WHERE id = %s", (user_id,))
        user_employee_id_result = cursor.fetchone()
        employee_id = user_employee_id_result['employee_id'] if user_employee_id_result else None

        if not employee_id:
            flash('Data karyawan Anda tidak ditemukan.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        # Periksa apakah pengajuan cuti milik karyawan ini dan statusnya masih pending
        cursor.execute("""
            SELECT leave_type, leave_days, manager_status, hrd_status
            FROM leave_applications
            WHERE id = %s AND employee_id = %s
        """, (application_id, employee_id))
        application_info = cursor.fetchone()

        if not application_info:
            flash('Pengajuan cuti tidak ditemukan atau Anda tidak memiliki izin untuk membatalkannya.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        if application_info['manager_status'] != 'pending' or application_info['hrd_status'] != 'pending':
            flash('Pengajuan cuti tidak dapat dibatalkan karena sudah diproses oleh manajer atau HRD.', 'danger')
            return redirect(url_for('pengajuan_cuti'))

        # Batalkan pengajuan cuti (misal: ubah status menjadi 'cancelled')
        cursor.execute("""
            UPDATE leave_applications
            SET manager_status = 'cancelled', hrd_status = 'cancelled', updated_at = NOW(),
                reason = CONCAT(reason, ' (Dibatalkan oleh Karyawan)')
            WHERE id = %s
        """, (application_id,))
        conn.commit()

        # Kembalikan saldo cuti yang telah dikurangi
        leave_type = application_info['leave_type']
        leave_days = application_info['leave_days']

        if leave_type == 'Cuti Tahunan':
            update_balance_query = "UPDATE employees SET annual_leave_balance = annual_leave_balance + %s WHERE id = %s"
            cursor.execute(update_balance_query, (leave_days, employee_id))
            conn.commit()
        elif leave_type == 'Cuti Roster':
            update_balance_query = "UPDATE employees SET roster_leave_balance = roster_leave_balance + %s WHERE id = %s"
            cursor.execute(update_balance_query, (leave_days, employee_id))
            conn.commit()

        flash('Pengajuan cuti berhasil dibatalkan dan saldo cuti dikembalikan.', 'success')

    except Error as e:
        conn.rollback()
        print(f"ERROR cancel_leave_application: {e}")
        flash(f"Gagal membatalkan pengajuan cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()

    return redirect(url_for('pengajuan_cuti'))



# ------------------------------------------------------------------------------ #
# --- Rute pengajuan lembur ----
# ------------------------------------------------------------------------------ #
@app.route('/pengajuan_lembur')
@login_required
@role_required(['karyawan'])
def pengajuan_lembur():
    user_id = session.get('user_id')
    employee_id = None
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT employee_id FROM users WHERE id = %s", (user_id,))
            user_employee_id_result = cursor.fetchone()
            employee_id_for_user = user_employee_id_result['employee_id'] if user_employee_id_result else None

            if employee_id_for_user:
                employee_id = employee_id_for_user
        except Error as e:
            print(f"ERROR pengajuan_lembur: {e}")
            flash('Gagal mengambil data karyawan.', 'danger')
        finally:
            if conn:
                conn.close()

    return render_template('karyawan/pengajuan_lembur.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           employee_id=employee_id,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/submit_pengajuan_lembur', methods=['POST'])
@login_required
@role_required(['karyawan'])
def submit_pengajuan_lembur():
    employee_id = request.form['employee_id']
    date_str = request.form['date']
    start_time = request.form['start_time']
    end_time = request.form['end_time']
    task_description = request.form['task_description']

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('pengajuan_lembur'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT name, manager_id FROM employees WHERE id = %s", (employee_id,))
        employee_info = cursor.fetchone()
        if not employee_info:
            flash('Data karyawan tidak ditemukan.', 'danger')
            return redirect(url_for('pengajuan_lembur'))

        employee_name = employee_info['name']
        manager_id = employee_info['manager_id']

        lembur_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        # Hitung durasi dalam jam (perhitungan sederhana, mungkin perlu yang lebih kuat untuk melintasi tengah malam)
        time_format = '%H:%M'
        start_dt = datetime.strptime(start_time, time_format)
        end_dt = datetime.strptime(end_time, time_format)

        # Tangani kasus di mana end_time melintasi tengah malam
        if end_dt < start_dt:
            end_dt += timedelta(days=1)

        duration_td = end_dt - start_dt
        duration_hours = duration_td.total_seconds() / 3600

        application_id = str(uuid.uuid4())

        cursor.execute("""
            INSERT INTO lembur_applications (
                id, employee_id, employee_name, date, start_time, end_time, duration_hours,
                task_description, manager_id, manager_status, hrd_status, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())
        """, (
            application_id, employee_id, employee_name, lembur_date, start_time, end_time,
            duration_hours, task_description, manager_id, 'pending', 'pending'
        ))
        conn.commit()
        flash('Pengajuan lembur berhasil diajukan!', 'success')
        return redirect(url_for('pengajuan_lembur'))

    except ValueError:
        flash('Format tanggal atau waktu tidak valid. GunakanYYYY-MM-DD untuk tanggal dan HH:MM untuk waktu.', 'danger')
    except Error as e:
        conn.rollback()
        print(f"ERROR submit_pengajuan_lembur: {e}")
        flash(f"Gagal mengajukan lembur: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('pengajuan_lembur'))

# --- Rute PLACEHOLDER BARU UNTUK MANAJEMEN PROFIL PENGGUNA ---
@app.route('/my_profile')
@login_required
def my_profile():
    user_id = session.get('user_id')
    employee_data = None
    user_account_data = g.user

    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            # Ambil employee_id dari tabel users yang sudah ada di g.user
            employee_id_for_user = user_account_data.get('employee_id')

            if employee_id_for_user:
                cursor.execute("SELECT * FROM employees WHERE id = %s", (employee_id_for_user,))
                employee_data = cursor.fetchone()

                if employee_data:
                    # Hitung masa_kerja
                    if employee_data.get('hire_date'):
                        try:
                            hire_date_obj = employee_data['hire_date']
                            today = date.today()
                            delta = today - hire_date_obj
                            years = delta.days // 365
                            remaining_days = delta.days % 365
                            months = remaining_days // 30
                            employee_data['masa_kerja'] = f"{years} tahun {months} bulan"
                        except Exception as e:
                            print(f"Error calculating masa_kerja for {employee_data.get('name')}: {e}")
                            employee_data['masa_kerja'] = "N/A"
                    else:
                        employee_data['masa_kerja'] = "N/A"

                    # Hitung umur
                    if employee_data.get('birth_date'):
                        try:
                            birth_date_obj = employee_data['birth_date']
                            today = date.today()
                            age = today.year - birth_date_obj.year - ((today.month, today.day) < (birth_date_obj.month, birth_date_obj.day))
                            employee_data['umur'] = f"{age} tahun"
                        except Exception as e:
                            print(f"Error calculating umur for {employee_data.get('name')}: {e}")
                            employee_data['umur'] = "N/A"
                    else:
                        employee_data['umur'] = "N/A"

                    # Dapatkan Nama Manajer jika manager_id ada
                    if employee_data.get('manager_id'):
                        cursor.execute("SELECT name FROM employees WHERE id = %s LIMIT 1", (employee_data['manager_id'],))
                        manager_employee_info = cursor.fetchone()
                        employee_data['manager_name'] = manager_employee_info['name'] if manager_employee_info else 'Manajer Tidak Ditemukan'
                    else:
                        employee_data['manager_name'] = 'Belum Ditentukan'
                else:
                    flash('Data karyawan tidak ditemukan untuk akun ini.', 'warning')
            else:
                flash('Akun Anda tidak terhubung dengan data karyawan. Silakan hubungi HRD/Admin.', 'info')

        except Error as e:
            print(f"ERROR my_profile: {e}")
            flash(f"Gagal memuat profil: {e}", "danger")
        finally:
            if conn:
                conn.close()

    return render_template(f'{g.user["role"]}/my_profile.html',
                           user=user_account_data,
                           employee=employee_data,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/profile_settings')
@login_required
def profile_settings():
    user_id = session.get('user_id')
    user_data = None
    employee_data_for_user = None
    unlinked_employees = []

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()

        if not user_data:
            flash('Data pengguna tidak ditemukan.', 'danger')
            return redirect(url_for('index'))

        # Dapatkan data karyawan yang sedang terhubung, jika ada
        if user_data.get('employee_id'):
            cursor.execute("SELECT id, name, nik, jabatan FROM employees WHERE id = %s", (user_data['employee_id'],))
            employee_data_for_user = cursor.fetchone()

        # Dapatkan semua karyawan yang TIDAK terhubung ke pengguna mana pun (untuk opsi penautan)
        # DAN sertakan karyawan yang sedang terhubung dalam daftar untuk pemilihan
        cursor.execute("""
            SELECT e.id, e.name AS full_name, e.nik, e.jabatan
            FROM employees e
            LEFT JOIN users u ON e.id = u.employee_id
            WHERE u.employee_id IS NULL OR e.id = %s
            ORDER BY e.name ASC
        """, (user_data.get('employee_id'),))
        unlinked_employees = cursor.fetchall()

    except Error as e:
        print(f"ERROR profile_settings (GET): {e}")
        flash(f"Gagal memuat pengaturan profil: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{g.user["role"]}/profile_settings.html',
                           user=user_data,
                           employee=employee_data_for_user,
                           unlinked_employees=unlinked_employees,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_profile_settings', methods=['POST'])
@login_required
def update_profile_settings():
    user_id = session.get('user_id')
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('profile_settings'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Ambil data pengguna saat ini untuk mendapatkan employee_id yang ada
        cursor.execute("SELECT username, employee_id FROM users WHERE id = %s", (user_id,))
        current_user_info = cursor.fetchone()
        if not current_user_info:
            flash('Pengguna tidak ditemukan.', 'danger')
            return redirect(url_for('profile_settings'))

        new_username = request.form['username'].strip()
        new_employee_id = request.form.get('employee_id')

        # Tangani string kosong untuk employee_id dari form
        if new_employee_id == '':
            new_employee_id = None

        # Validasi keunikan new_username (tidak termasuk pengguna saat ini)
        cursor.execute("SELECT COUNT(*) AS count FROM users WHERE username = %s AND id != %s", (new_username, user_id))
        username_exists_raw_result = cursor.fetchone()
        # print(f"DEBUG: In update_profile_settings (username check), username_exists_raw_result: {username_exists_raw_result}, type: {type(username_exists_raw_result)}")

        username_exists = False
        if username_exists_raw_result is not None and 'count' in username_exists_raw_result:
            try:
                username_count = username_exists_raw_result['count']
                if username_count > 0:
                    username_exists = True
            except Exception as e:
                print(f"ERROR: Unexpected error when processing username_exists_raw_result: {e}. Raw result: {username_exists_raw_result}")

        # print(f"DEBUG: After processing (username check), username_exists: {username_exists}")

        if username_exists:
            flash('Username sudah digunakan oleh pengguna lain.', 'danger')
            return redirect(url_for('profile_settings'))

        # Validasi penautan new_employee_id (jika berubah)
        if new_employee_id and new_employee_id != current_user_info['employee_id']:
            # Periksa apakah new employee_id ada di tabel employees
            cursor.execute("SELECT COUNT(*) AS count FROM employees WHERE id = %s", (new_employee_id,))
            employee_exists_raw_result = cursor.fetchone()
            # print(f"DEBUG: In update_profile_settings (employee_id exists check), employee_exists_raw_result: {employee_exists_raw_result}, type: {type(employee_exists_raw_result)}")

            employee_exists = False
            if employee_exists_raw_result is not None and 'count' in employee_exists_raw_result:
                try:
                    employee_count = employee_exists_raw_result['count']
                    if employee_count > 0:
                        employee_exists = True
                except Exception as e:
                    print(f"ERROR: Unexpected error when processing employee_exists_raw_result: {e}. Raw result: {employee_exists_raw_result}")

            # print(f"DEBUG: After processing (employee_id exists check), employee_exists: {employee_exists}")

            if not employee_exists:
                flash('ID Karyawan yang dipilih tidak valid.', 'danger')
                return redirect(url_for('profile_settings'))

            # Periksa apakah new employee_id sudah terhubung ke pengguna lain
            cursor.execute("SELECT COUNT(*) AS count FROM users WHERE employee_id = %s AND id != %s", (new_employee_id, user_id))
            employee_linked_raw_result = cursor.fetchone()
            # print(f"DEBUG: In update_profile_settings (employee_id linked check), employee_linked_raw_result: {employee_linked_raw_result}, type: {type(employee_linked_raw_result)}")

            employee_linked_exists = False
            if employee_linked_raw_result is not None and 'count' in employee_linked_raw_result:
                try:
                    employee_linked_count = employee_linked_raw_result['count']
                    if employee_linked_count > 0:
                        employee_linked_exists = True
                except Exception as e:
                    print(f"ERROR: Unexpected error when processing employee_linked_raw_result: {e}. Raw result: {employee_linked_raw_result}")

            # print(f"DEBUG: After processing (employee_id linked check), employee_linked_exists: {employee_linked_exists}")

            if employee_linked_exists:
                flash('Karyawan ini sudah terhubung dengan akun pengguna lain.', 'danger')
                return redirect(url_for('profile_settings'))

        # Perbarui username dan employee_id pengguna
        cursor.execute("""
            UPDATE users SET username = %s, employee_id = %s, updated_at = NOW()
            WHERE id = %s
        """, (new_username, new_employee_id, user_id))

        # Tangani unggahan foto profil
        profile_pic_file = request.files.get('profile_pic')
        employee_data_for_pic = None
        if new_employee_id:
            cursor.execute("SELECT profile_pic_url FROM employees WHERE id = %s", (new_employee_id,))
            employee_data_for_pic = cursor.fetchone()

        # Inisialisasi profile_pic_url untuk update database
        profile_pic_url = employee_data_for_pic.get('profile_pic_url') if employee_data_for_pic else None

        if profile_pic_file and allowed_file(profile_pic_file.filename) and is_image_file(profile_pic_file.filename):
            if not new_employee_id:
                flash('Tidak dapat mengunggah foto profil. Akun Anda belum terhubung dengan data karyawan.', 'warning')
            else:
                filename = secure_filename(profile_pic_file.filename)
                unique_filename = f"{uuid.uuid4().hex}_{filename}"
                file_path = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], unique_filename)

                try:
                    # Simpan file yang diunggah
                    profile_pic_file.save(file_path)

                    # Hapus foto profil lama jika ada
                    if employee_data_for_pic and employee_data_for_pic['profile_pic_url']:
                        # Perbaikan: sekarang profile_pic_url hanya berisi nama file, jadi tambahkan path manual
                        old_file_to_delete = os.path.join(app.config['UPLOAD_FOLDER_PROFILE_PICS'], employee_data_for_pic['profile_pic_url'])
                        if os.path.exists(old_file_to_delete):
                            os.remove(old_file_to_delete)
                            print(f"DEBUG: Foto profil lama '{old_file_to_delete}' dihapus.")
                        else:
                            print(f"WARNING: File foto profil lama tidak ditemukan di path: {old_file_to_delete}")

                    # *** PERBAIKAN PENTING DI SINI ***
                    # Hanya simpan nama file unik ke database, bukan URL lengkap.
                    profile_pic_url = unique_filename

                    # Perbarui profile_pic_url karyawan
                    cursor.execute("UPDATE employees SET profile_pic_url = %s, updated_at = NOW() WHERE id = %s", (profile_pic_url, new_employee_id))
                    conn.commit()
                    flash('Foto profil berhasil diunggah.', 'success')
                except Exception as e:
                    conn.rollback()
                    flash(f'Terjadi kesalahan saat mengunggah foto profil: {e}', 'danger')
                    print(f"ERROR: Gagal mengunggah foto profil. {e}")

        elif profile_pic_file and not (allowed_file(profile_pic_file.filename) and is_image_file(profile_pic_file.filename)):
            flash('Format file foto profil tidak didukung. Harap unggah file gambar (png, jpg, jpeg, gif).', 'danger')


        conn.commit()
        flash('Pengaturan profil berhasil diperbarui!', 'success')
        return redirect(url_for('profile_settings'))

    except Error as e:
        conn.rollback()
        print(f"ERROR update_profile_settings: {e}")
        flash(f"Gagal memperbarui pengaturan profil: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('profile_settings'))

@app.route('/change_password')
@login_required
def change_password():
    flash('Ini adalah halaman ubah password.', 'info')
    return render_template(f'{g.user["role"]}/change_password.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

# Rute BARU: Hapus Karyawan
@app.route('/delete_employee/<id>', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def delete_employee(id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('employees_list'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Periksa apakah karyawan ada dan dapatkan profile_pic_url
        cursor.execute("SELECT profile_pic_url FROM employees WHERE id = %s", (id,))
        employee_to_delete = cursor.fetchone()

        if not employee_to_delete:
            flash('Karyawan tidak ditemukan.', 'danger')
            return redirect(url_for('employees_list'))

        # Hapus akun pengguna terkait terlebih dahulu (jika ada)
        cursor.execute("DELETE FROM users WHERE employee_id = %s", (id,))

        # Hapus file foto profil jika ada
        if employee_to_delete['profile_pic_url']:
            relative_path = employee_to_delete['profile_pic_url'].replace(url_for('static', filename=''), 'static/')
            file_path = os.path.join(app.root_path, relative_path)
            if os.path.exists(file_path):
                os.remove(file_path)
                print(f"DEBUG: File foto profil '{file_path}' berhasil dihapus.")
            else:
                print(f"WARNING: File foto profil tidak ditemukan di path: {file_path}")

        # Kemudian hapus karyawan
        cursor.execute("DELETE FROM employees WHERE id = %s", (id,))
        conn.commit()
        flash('Karyawan dan akun terkait berhasil dihapus.', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR delete_employee: {e}")
        flash(f"Gagal menghapus karyawan: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('employees_list'))


@app.route('/inbox')
@login_required
def inbox():
    return render_template(f'{g.user["role"]}/inbox.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

# Tambahkan halaman placeholder.html jika belum ada
# File ini bisa sangat sederhana, cukup berisi pesan dan extends base.html
# Anda bisa membuat file ini secara manual atau saya bisa membuatkannya jika Anda mau
# Jika Anda memilih untuk tidak membuat file ini, Anda bisa mengarahkan rute ini ke dashboard
# atau ke halaman error custom.
@app.route('/placeholder')
@login_required
def placeholder():
    return render_template(f'{g.user["role"]}/placeholder.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           css_version=css_version,
                           now=datetime.now())

# Rute Manajemen Kelayakan Cuti & Saldo
@app.route('/leave_eligibility_management')
@login_required
@role_required(['admin', 'hrd'])
def leave_eligibility_management():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data['role']

    employees_dki_jakarta = []
    employees_ketapang = []
    employees_batam = []
    employees_site_bentawak = []
    employees_other = [] # Untuk lokasi penempatan lain

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template(f'{current_user_role}/leave_eligibility_management.html',
                               user=current_user_data,
                               current_user_display_name=current_user_display_name,
                               current_user_display_jabatan=current_user_display_jabatan,
                               employees_dki_jakarta=employees_dki_jakarta,
                               employees_ketapang=employees_ketapang,
                               employees_batam=employees_batam,
                               employees_site_bentawak=employees_site_bentawak,
                               css_version=css_version,
                               now=datetime.now())
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT id, nik, name, placement_city, annual_leave_balance, roster_leave_balance,
                   hire_date, jabatan, golongan
            FROM employees
            ORDER BY name ASC
        """)
        all_employees = cursor.fetchall()

        for employee in all_employees:
            employee_placement_city_lower = employee['placement_city'].lower() if employee['placement_city'] else ''

            # Tentukan kelayakan cuti
            eligible_types = []
            if employee_placement_city_lower in ['dki jakarta', 'ketapang', 'batam']:
                eligible_types.append('Cuti Tahunan')
            if employee_placement_city_lower == 'site bentawak':
                eligible_types.append('Cuti Roster')

            employee['eligible_leave_types'] = ', '.join(eligible_types) if eligible_types else 'Tidak Ada'

            # NEW: Inisialisasi roster_leave_info untuk semua karyawan
            employee['roster_leave_info'] = {
                "eligible": False,
                "rule": "Tidak relevan",
                "work_cycle_weeks": 0,
                "leave_duration_weeks": 0,
                "leave_duration_days": 0,
                "current_cycle_progress_weeks": 0,
                "next_scheduled_leave_info": None,
                "upcoming_scheduled_leaves": [],
                "total_roster_leaves_earned": 0
            }

            # Hitung informasi cuti roster hanya untuk karyawan Site Bentawak
            if employee_placement_city_lower == 'site bentawak':
                # --- DEBUGGING PRINT START ---
                print(f"DEBUG: Processing employee {employee['name']} (NIK: {employee['nik']})")
                print(f"  hire_date: {employee.get('hire_date')} (Type: {type(employee.get('hire_date'))})")
                print(f"  jabatan: {employee.get('jabatan')} (Type: {type(employee.get('jabatan'))})")
                print(f"  golongan: {employee.get('golongan')} (Type: {type(employee.get('golongan'))})")
                # --- DEBUGGING PRINT END ---

                roster_info = calculate_roster_leave_info(
                    employee.get('hire_date'),
                    employee.get('jabatan'),
                    employee.get('golongan')
                )
                employee['roster_leave_info'] = roster_info # Timpa dengan info yang sebenarnya

            # Kelompokkan karyawan berdasarkan lokasi penempatan
            if employee_placement_city_lower == 'dki jakarta':
                employees_dki_jakarta.append(employee)
            elif employee_placement_city_lower == 'ketapang':
                employees_ketapang.append(employee)
            elif employee_placement_city_lower == 'batam':
                employees_batam.append(employee)
            elif employee_placement_city_lower == 'site bentawak':
                employees_site_bentawak.append(employee)
            else:
                employees_other.append(employee) # Jika ada lokasi lain, bisa ditambahkan tab baru atau diabaikan

    except Error as e:
        print(f"ERROR leave_eligibility_management: {e}")
        flash(f"Gagal memuat data kelayakan cuti: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{current_user_role}/leave_eligibility_management.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           employees_dki_jakarta=employees_dki_jakarta,
                           employees_ketapang=employees_ketapang,
                           employees_batam=employees_batam,
                           employees_site_bentawak=employees_site_bentawak,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/update_employee_leave_balances', methods=['POST'])
@login_required
@role_required(['admin', 'hrd'])
def update_employee_leave_balances():
    employee_id = request.form.get('employee_id')
    annual_balance = request.form.get('annual_leave_balance', type=int)
    # roster_balance tidak lagi digunakan untuk update saldo secara langsung di sini
    # Ini karena saldo roster dihitung dinamis berdasarkan aturan dan siklus.
    # Namun, kita tetap perlu mengambil nilai lama jika ada, agar tidak mengosongkan kolom di DB
    # jika ada data lama yang tersimpan.

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('leave_eligibility_management'))

    try:
        cursor = conn.cursor(dictionary=True) # Gunakan dictionary=True untuk akses kolom yang lebih mudah

        # Ambil saldo roster_leave_balance yang ada saat ini dari DB
        # Ini penting agar kita tidak menimpa nilai yang mungkin ada (meskipun seharusnya 0 atau tidak relevan)
        cursor.execute("SELECT roster_leave_balance FROM employees WHERE id = %s", (employee_id,))
        current_roster_balance_row = cursor.fetchone()
        current_roster_balance = current_roster_balance_row['roster_leave_balance'] if current_roster_balance_row else 0

        # Update hanya annual_leave_balance. roster_leave_balance akan tetap pada nilai yang ada
        # atau 0 jika belum pernah diisi, karena perhitungannya dinamis.
        update_query = """
            UPDATE employees
            SET annual_leave_balance = %s, roster_leave_balance = %s, updated_at = NOW()
            WHERE id = %s
        """
        cursor.execute(update_query, (annual_balance, current_roster_balance, employee_id)) # Gunakan current_roster_balance
        conn.commit()
        flash('Saldo cuti tahunan karyawan berhasil diperbarui!', 'success') # Pesan yang lebih spesifik

    except Error as e:
        conn.rollback()
        print(f"ERROR update_employee_leave_balances: {e}")
        flash(f"Gagal memperbarui saldo cuti: {str(e)}", "danger")
    finally:
        if conn:
            conn.close()
    return redirect(url_for('leave_eligibility_management'))


# ------------------------------------------------------------------------------ #
# --- Rute pengajuan izin ----
# ------------------------------------------------------------------------------ #
@app.route('/pengajuan_izin', methods=['GET', 'POST'])
@login_required
@role_required(['karyawan'])
def pengajuan_izin():
    history = []
    current_employee_id = g.user.get('employee_id')

    if not current_employee_id:
        flash('Data karyawan tidak lengkap. Mohon hubungi administrator.', 'danger')
        return redirect(url_for('dashboard'))

    conn = get_mysql_connection()

    if request.method == 'POST':
        izin_type = request.form['permission_type']
        start_date = request.form['start_date']
        end_date = request.form['end_date']
        reason = request.form['reason']
        attachment = request.files.get('attachment')
        attachment_path = None

        if attachment and attachment.filename:
            filename = secure_filename(attachment.filename)
            unique_filename = str(uuid.uuid4()) + "_" + filename
            attachment_path = os.path.join('uploads', 'permission_files', unique_filename)
            full_path = os.path.join(app.root_path, 'static', attachment_path)
            attachment.save(full_path)

        if conn:
            try:
                cursor = conn.cursor()
                sql = """
                    INSERT INTO izin_applications (id, employee_id, employee_name, izin_type, start_date, end_date, izin_days, reason, manager_status, hrd_status, created_at, updated_at, attachment_path)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', 'pending', NOW(), NOW(), %s)
                """

                employee_name = g.user.get('name', 'Nama Karyawan Tidak Ditemukan')

                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
                izin_days = (end_date_obj - start_date_obj).days + 1

                izin_id = str(uuid.uuid4())

                cursor.execute(sql, (
                    izin_id,
                    current_employee_id,
                    employee_name,
                    izin_type,
                    start_date,
                    end_date,
                    izin_days,
                    reason,
                    attachment_path,
                ))
                conn.commit()
                flash('Pengajuan izin berhasil dikirim.', 'success')
            except Error as e:
                print(f"ERROR saat menyimpan pengajuan izin: {e}")
                flash('Terjadi kesalahan saat mengajukan izin.', 'danger')
            finally:
                conn.close()
                return redirect(url_for('pengajuan_izin'))

    # Jika request adalah GET, ambil riwayat pengajuan izin
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Mengambil manager_status, hrd_status, dan nama manajer
            sql_query_history = """
                SELECT
                    ia.id, ia.izin_type, ia.start_date, ia.end_date,
                    DATEDIFF(ia.end_date, ia.start_date) + 1 AS izin_days,
                    ia.reason, ia.attachment_path,
                    ia.manager_status, ia.hrd_status,
                    m.name AS manager_name,
                    ia.created_at, ia.updated_at
                FROM izin_applications ia
                LEFT JOIN employees m ON ia.manager_id = m.id
                WHERE ia.employee_id = %s
                ORDER BY ia.created_at DESC
            """
            cursor.execute(sql_query_history, (current_employee_id,))
            history = cursor.fetchall()

            # Catatan: Untuk nama HRD spesifik, tabel izin_applications perlu kolom hrd_id.
            # Jika tidak ada, kita bisa mengambil nama HRD umum jika ada, atau biarkan kosong.
            # Untuk demo ini, kita akan menambahkan placeholder hrd_name
            for item in history:
                item['hrd_name'] = None # Default, bisa diisi jika ada logika untuk HRD spesifik
                # Jika Anda memiliki satu HRD utama yang ingin ditampilkan namanya
                # Anda bisa mengambilnya di sini dan menetapkannya ke item['hrd_name']
                # Contoh:
                # cursor.execute("SELECT name FROM employees WHERE role = 'hrd' LIMIT 1")
                # hrd_data = cursor.fetchone()
                # if hrd_data:
                #     item['hrd_name'] = hrd_data['name']

        except Error as e:
            print(f"ERROR mengambil riwayat izin: {e}")
        finally:
            if conn:
                conn.close()

    return render_template('karyawan/pengajuan_izin.html', user=g.user, history=history, now=datetime.now())

# Fungsi untuk mengedit pengajuan izin
@app.route('/karyawan/edit_izin/<string:izin_id>', methods=['POST'])
@login_required
@role_required(['karyawan'])
def edit_izin(izin_id):
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)

            current_employee_id = g.user.get('employee_id')
            if not current_employee_id:
                flash('Data karyawan tidak lengkap. Mohon hubungi administrator.', 'danger')
                return redirect(url_for('dashboard'))

            sql_select = "SELECT * FROM izin_applications WHERE id = %s AND employee_id = %s"
            cursor.execute(sql_select, (izin_id, current_employee_id))
            izin_data = cursor.fetchone()

            if not izin_data:
                flash('Pengajuan izin tidak ditemukan atau Anda tidak memiliki izin untuk mengeditnya.', 'danger')
                return redirect(url_for('pengajuan_izin'))

            # Periksa manager_status untuk mengizinkan edit
            if izin_data['manager_status'] != 'pending':
                flash('Pengajuan izin yang sudah diproses tidak dapat diedit.', 'danger')
                return redirect(url_for('pengajuan_izin'))

            izin_type = request.form['permission_type']
            start_date = request.form['start_date']
            end_date = request.form['end_date']
            reason = request.form['reason']
            attachment = request.files.get('attachment')
            attachment_path = izin_data.get('attachment_path')

            if attachment and attachment.filename:
                if attachment_path and os.path.exists(os.path.join(app.root_path, 'static', attachment_path)):
                    try:
                        os.remove(os.path.join(app.root_path, 'static', attachment_path))
                    except OSError as e:
                        print(f"WARNING: Gagal menghapus lampiran lama {attachment_path}: {e}")

                filename = secure_filename(attachment.filename)
                unique_filename = str(uuid.uuid4()) + "_" + filename
                attachment_path = os.path.join('uploads', 'permission_files', unique_filename)
                full_path = os.path.join(app.root_path, 'static', attachment_path)
                attachment.save(full_path)
            elif 'attachment' in request.files and not attachment.filename:
                if attachment_path and os.path.exists(os.path.join(app.root_path, 'static', attachment_path)):
                    try:
                        os.remove(os.path.join(app.root_path, 'static', attachment_path))
                        attachment_path = None
                    except OSError as e:
                        print(f"WARNING: Gagal menghapus lampiran saat mengosongkan input {attachment_path}: {e}")


            sql_update = """
                UPDATE izin_applications
                SET izin_type = %s, start_date = %s, end_date = %s, reason = %s, attachment_path = %s, updated_at = NOW()
                WHERE id = %s AND employee_id = %s
            """
            cursor.execute(sql_update, (izin_type, start_date, end_date, reason, attachment_path, izin_id, current_employee_id))
            conn.commit()
            flash('Pengajuan izin berhasil diperbarui.', 'success')

        except Error as e:
            print(f"ERROR saat mengedit pengajuan izin (Database Error): {e}")
            flash(f'Terjadi kesalahan saat memperbarui izin: {e}', 'danger')
        except Exception as e:
            print(f"ERROR saat mengedit pengajuan izin (General Error): {e}")
            flash(f'Terjadi kesalahan umum saat memperbarui izin: {e}', 'danger')
        finally:
            if conn:
                conn.close()

    return redirect(url_for('pengajuan_izin'))

@app.route('/karyawan/delete_izin/<string:izin_id>', methods=['POST'])
@login_required
@role_required(['karyawan'])
def delete_izin(izin_id):
    conn = get_mysql_connection()
    if conn:
        try:
            current_employee_id = g.user.get('employee_id')
            if not current_employee_id:
                flash('Data karyawan tidak lengkap. Mohon hubungi administrator.', 'danger')
                return redirect(url_for('dashboard'))

            cursor = conn.cursor(dictionary=True)
            # Menggunakan manager_status untuk cek status
            cursor.execute("SELECT manager_status, attachment_path FROM izin_applications WHERE id = %s AND employee_id = %s", (izin_id, current_employee_id))
            izin_data = cursor.fetchone()

            if not izin_data:
                flash('Pengajuan izin tidak ditemukan.', 'danger')
                return redirect(url_for('pengajuan_izin'))

            # Periksa manager_status untuk mengizinkan hapus
            if izin_data['manager_status'] != 'pending':
                flash('Pengajuan izin yang sudah diproses tidak dapat dihapus.', 'danger')
                return redirect(url_for('pengajuan_izin'))

            if izin_data['attachment_path']:
                file_path = os.path.join(app.root_path, 'static', izin_data['attachment_path'])
                if os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except OSError as e:
                        print(f"WARNING: Gagal menghapus file lampiran {file_path}: {e}")

            cursor.execute("DELETE FROM izin_applications WHERE id = %s AND employee_id = %s", (izin_id, current_employee_id))
            conn.commit()
            flash('Pengajuan izin berhasil dihapus.', 'success')
        except Error as e:
            print(f"ERROR saat menghapus izin: {e}")
            flash(f'Terjadi kesalahan saat menghapus izin: {e}', 'danger')
        finally:
            if conn:
                conn.close()
    return redirect(url_for('pengajuan_izin'))

# Tampilkan detail izin dan tombol persetujuan
@app.route('/izin/<izin_id>', methods=['GET'])
@login_required
def izin_detail(izin_id):
    izin = None
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            query = """
                SELECT p.*, e.name AS employee_name, d.name as division_name, dep.name as department_name,
                       mgr.name as manager_name, hrd.name as hrd_name, sm.name as site_manager_name
                FROM permissions p
                JOIN employees e ON p.employee_id = e.id
                LEFT JOIN divisions d ON e.division_id = d.id
                LEFT JOIN departments dep ON e.department_id = dep.id
                LEFT JOIN employees mgr ON p.manager_id = mgr.id
                LEFT JOIN employees hrd ON p.hrd_id = hrd.id
                LEFT JOIN employees sm ON p.site_manager_id = sm.id
                WHERE p.id = %s
            """
            cursor.execute(query, (izin_id,))
            izin = cursor.fetchone()
        except Error as e:
            print(f"ERROR izin_detail: {e}")
        finally:
            conn.close()

    if not izin:
        flash('Pengajuan izin tidak ditemukan.', 'danger')
        return redirect(url_for('izin_list'))

    return render_template('karyawan/izin_detail.html', user=g.user, izin=izin)

# Unduh lampiran izin
@app.route('/izin/download/<filename>')
@login_required
def download_permission_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER_PERMISSION_FILES'], filename)

# Proses persetujuan izin
@app.route('/izin/<izin_id>/approve', methods=['POST'])
@login_required
def approve_izin(izin_id):
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            izin = get_izin_by_id(izin_id)
            if not izin:
                flash('Pengajuan izin tidak ditemukan.', 'danger')
                return redirect(url_for('izin_list'))

            user_id = session['user_id']
            user_role = session['user_role']

            update_query = ""

            # Cek siapa yang menyetujui dan update status yang relevan
            if user_role == 'manager' and izin['manager_id'] == user_id and izin['manager_approval_status'] == 'Pending':
                update_query = "UPDATE permissions SET manager_approval_status = 'Approved' WHERE id = %s"
            elif user_role == 'hrd' and izin['hrd_id'] == user_id and izin['hrd_approval_status'] == 'Pending':
                update_query = "UPDATE permissions SET hrd_approval_status = 'Approved' WHERE id = %s"
            elif user_role == 'site_manager' and izin['site_manager_id'] == user_id and izin['site_manager_approval_status'] == 'Pending':
                update_query = "UPDATE permissions SET site_manager_approval_status = 'Approved' WHERE id = %s"

            if update_query:
                cursor.execute(update_query, (izin_id,))
                conn.commit()

                # Cek status total setelah persetujuan
                updated_izin = get_izin_by_id(izin_id)

                # Tentukan kriteria persetujuan final
                is_manager_approved = updated_izin['manager_approval_status'] == 'Approved'
                is_hrd_approved = updated_izin['hrd_approval_status'] == 'Approved'
                is_site_manager_approved = updated_izin['site_manager_approval_status'] == 'Approved' or updated_izin['site_manager_approval_status'] == 'N/A'

                if is_manager_approved and is_hrd_approved and is_site_manager_approved:
                    final_query = "UPDATE permissions SET status = 'Approved' WHERE id = %s"
                    cursor.execute(final_query, (izin_id,))
                    conn.commit()
                    flash(f"Pengajuan izin berhasil disetujui secara final.", 'success')
                else:
                    flash('Persetujuan berhasil, menunggu persetujuan dari pihak lain.', 'success')

            else:
                flash('Anda tidak memiliki hak untuk menyetujui pengajuan ini atau statusnya sudah diubah.', 'warning')
        except Error as e:
            print(f"ERROR approve_izin: {e}")
            flash('Terjadi kesalahan saat menyetujui izin.', 'danger')
        finally:
            conn.close()

    return redirect(url_for('izin_detail', izin_id=izin_id))

# Proses penolakan izin
@app.route('/izin/<izin_id>/reject', methods=['POST'])
@login_required
def reject_izin(izin_id):
    rejection_reason = request.form.get('rejection_reason')
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            query = "UPDATE permissions SET status = 'Rejected', rejection_reason = %s WHERE id = %s"
            cursor.execute(query, (rejection_reason, izin_id))
            conn.commit()
            flash('Pengajuan izin berhasil ditolak.', 'success')
        except Error as e:
            print(f"ERROR reject_izin: {e}")
            flash('Terjadi kesalahan saat menolak izin.', 'danger')
        finally:
            conn.close()

    return redirect(url_for('izin_detail', izin_id=izin_id))


# ------------------------------------------------------------------------------ #
# --- Rute untuk SPPD ----
# ------------------------------------------------------------------------------ #
# Rute untuk menampilkan halaman pengajuan SPPD
@app.route('/pengajuan_sppd')
@login_required(role='karyawan')
def pengajuan_sppd():
    employee_id = session.get('employee_id')
    sppd_list = []
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute("""
                SELECT sppd.*, employees.name AS employee_name
                FROM sppd
                JOIN employees ON sppd.employee_id = employees.id
                WHERE sppd.employee_id = %s
                ORDER BY sppd.submission_date DESC
            """, (employee_id,))
            sppd_list = cursor.fetchall()
            # Format tanggal
            for sppd in sppd_list:
                sppd['submission_date_formatted'] = sppd['submission_date'].strftime('%d %B %Y') if sppd['submission_date'] else '-'
        except Error as e:
            print(f"Error fetching SPPD list: {e}")
            flash('Gagal mengambil data SPPD.', 'danger')
        finally:
            conn.close()
    return render_template('karyawan/pengajuan_sppd.html', sppd_list=sppd_list)

# Rute untuk memproses pengajuan SPPD
@app.route('/submit_sppd', methods=['POST'])
@login_required(role='karyawan')
def submit_sppd():
    employee_id = session.get('employee_id')
    if not employee_id:
        flash('Sesi karyawan tidak ditemukan.', 'danger')
        return redirect(url_for('pengajuan_sppd'))

    # Ambil data dari form
    destination = request.form.get('destination')
    reason = request.form.get('reason')
    start_date_str = request.form.get('start_date')
    end_date_str = request.form.get('end_date')
    attachment = request.files.get('attachment')

    # Validasi input
    if not all([destination, reason, start_date_str, end_date_str]):
        flash('Semua bidang wajib diisi!', 'danger')
        return redirect(url_for('pengajuan_sppd'))

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Format tanggal tidak valid.', 'danger')
        return redirect(url_for('pengajuan_sppd'))

    attachment_path = None
    if attachment and attachment.filename:
        filename = secure_filename(f"{uuid.uuid4()}_{attachment.filename}")
        attachment_path = os.path.join('uploads', 'sppd_attachments', filename)
        attachment.save(os.path.join(app.root_path, 'static', attachment_path))
        print(f"File saved to: {os.path.join(app.root_path, 'static', attachment_path)}") # Tambahkan debug log

    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor()
            new_sppd_id = str(uuid.uuid4())
            submission_date = datetime.now()
            status = 'Diajukan'

            cursor.execute("""
                INSERT INTO sppd (id, employee_id, destination, reason, start_date, end_date, attachment_path, status, submission_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (new_sppd_id, employee_id, destination, reason, start_date, end_date, attachment_path, status, submission_date))
            conn.commit()
            flash('Pengajuan SPPD berhasil dibuat!', 'success')
        except Error as e:
            print(f"Error submitting SPPD: {e}")
            flash('Terjadi kesalahan saat mengajukan SPPD.', 'danger')
            # Hapus file yang diunggah jika ada error
            if attachment_path and os.path.exists(os.path.join(app.root_path, 'static', attachment_path)):
                os.remove(os.path.join(app.root_path, 'static', attachment_path))
        finally:
            conn.close()

    return redirect(url_for('pengajuan_sppd'))

# Rute untuk mengedit SPPD
@app.route('/edit_sppd/<sppd_id>', methods=['POST'])
@login_required(role='karyawan')
def edit_sppd(sppd_id):
    employee_id = session.get('employee_id')
    destination = request.form.get('edit_destination')
    reason = request.form.get('edit_reason')
    start_date_str = request.form.get('edit_start_date')
    end_date_str = request.form.get('edit_end_date')
    attachment = request.files.get('edit_attachment')

    if not all([destination, reason, start_date_str, end_date_str]):
        flash('Semua bidang wajib diisi!', 'danger')
        return redirect(url_for('pengajuan_sppd'))

    try:
        start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        flash('Format tanggal tidak valid.', 'danger')
        return redirect(url_for('pengajuan_sppd'))

    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Ambil data SPPD lama
            cursor.execute("SELECT * FROM sppd WHERE id = %s AND employee_id = %s", (sppd_id, employee_id))
            sppd = cursor.fetchone()
            if not sppd:
                flash('SPPD tidak ditemukan atau Anda tidak memiliki izin untuk mengeditnya.', 'danger')
                return redirect(url_for('pengajuan_sppd'))

            attachment_path = sppd['attachment_path']
            if attachment and attachment.filename:
                # Hapus lampiran lama jika ada
                if attachment_path and os.path.exists(os.path.join(app.root_path, 'static', attachment_path)):
                    os.remove(os.path.join(app.root_path, 'static', attachment_path))

                filename = secure_filename(f"{uuid.uuid4()}_{attachment.filename}")
                attachment_path = os.path.join('uploads', 'sppd_attachments', filename)
                attachment.save(os.path.join(app.root_path, 'static', attachment_path))

            # Update data SPPD
            cursor.execute("""
                UPDATE sppd SET destination = %s, reason = %s, start_date = %s, end_date = %s, attachment_path = %s, status = 'Diajukan'
                WHERE id = %s
            """, (destination, reason, start_date, end_date, attachment_path, sppd_id))
            conn.commit()
            flash('SPPD berhasil diperbarui!', 'success')
        except Error as e:
            print(f"Error editing SPPD: {e}")
            flash('Terjadi kesalahan saat memperbarui SPPD.', 'danger')
        finally:
            conn.close()

    return redirect(url_for('pengajuan_sppd'))

# Rute untuk menghapus SPPD
@app.route('/delete_sppd/<sppd_id>', methods=['POST'])
@login_required(role='karyawan')
def delete_sppd(sppd_id):
    employee_id = session.get('employee_id')
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor(dictionary=True)
            # Ambil data SPPD lama
            cursor.execute("SELECT * FROM sppd WHERE id = %s AND employee_id = %s", (sppd_id, employee_id))
            sppd = cursor.fetchone()
            if not sppd:
                flash('SPPD tidak ditemukan atau Anda tidak memiliki izin untuk menghapusnya.', 'danger')
                return redirect(url_for('pengajuan_sppd'))

            # Hapus lampiran jika ada
            if sppd['attachment_path'] and os.path.exists(os.path.join(app.root_path, 'static', sppd['attachment_path'])):
                os.remove(os.path.join(app.root_path, 'static', sppd['attachment_path']))

            cursor.execute("DELETE FROM sppd WHERE id = %s", (sppd_id,))
            conn.commit()
            flash('SPPD berhasil dihapus.', 'success')
        except Error as e:
            print(f"Error deleting SPPD: {e}")
            flash('Terjadi kesalahan saat menghapus SPPD.', 'danger')
        finally:
            conn.close()
    return redirect(url_for('pengajuan_sppd'))

# ------------------------------------------------------------------------------ #
# --- Proses report / laporan ----
# ------------------------------------------------------------------------------ #
@app.route('/reports')
@login_required
def reports():
    if g.user['role'] not in ['admin', 'hrd', 'manager']:
        flash('Anda tidak memiliki izin untuk mengakses halaman ini.', 'danger')
        return redirect(url_for('dashboard'))

    conn = None
    employee_distribution_by_golongan = {}
    employee_distribution_by_department = {}
    employee_distribution_by_division = {}
    leave_trends_data = {'labels': [], 'datasets': []}
    application_statistics_data = {}
    current_year = datetime.now().year

    try:
        conn = get_mysql_connection()
        cursor = conn.cursor(dictionary=True)

        # 1. Employee Distribution by Golongan (Pie Chart)
        cursor.execute("SELECT golongan, COUNT(*) as count FROM employees GROUP BY golongan")
        golongan_data = cursor.fetchall()
        labels = [d['golongan'] for d in golongan_data]
        counts = [d['count'] for d in golongan_data]
        # Generate dynamic colors (you might want to define a fixed palette for consistency)
        colors = ["#" + ''.join([random.choice('0123456789ABCDEF') for j in range(6)]) for i in labels]
        employee_distribution_by_golongan = {
            'labels': labels,
            'counts': counts,
            'colors': colors
        }

        # 2. Employee Distribution by Department (Pie Chart)
        cursor.execute("SELECT department, COUNT(*) as count FROM employees GROUP BY department")
        department_data = cursor.fetchall()
        labels_dept = [d['department'] for d in department_data]
        counts_dept = [d['count'] for d in department_data]
        colors_dept = ["#" + ''.join([random.choice('0123456789ABCDEF') for j in range(6)]) for i in labels_dept]
        employee_distribution_by_department = {
            'labels': labels_dept,
            'counts': counts_dept,
            'colors': colors_dept
        }

        # 3. Employee Distribution by Division (Pie Chart)
        cursor.execute("SELECT division, COUNT(*) as count FROM employees GROUP BY division")
        division_data = cursor.fetchall()
        labels_div = [d['division'] for d in division_data]
        counts_div = [d['count'] for d in division_data]
        colors_div = ["#" + ''.join([random.choice('0123456789ABCDEF') for j in range(6)]) for i in labels_div]
        employee_distribution_by_division = {
            'labels': labels_div,
            'counts': counts_div,
            'colors': colors_div
        }

        # 4. Leave Trends Data (Line Chart)
        # Fetch leave data for the current year, grouped by month
        cursor.execute("""
            SELECT
                DATE_FORMAT(start_date, '%Y-%m') AS month,
                leave_type,
                COUNT(*) AS count
            FROM leave_applications
            WHERE YEAR(start_date) = %s
            GROUP BY DATE_FORMAT(start_date, '%Y-%m'), leave_type
            ORDER BY month, leave_type
        """, (current_year,))
        leave_data_raw = cursor.fetchall()

        # Process leave data for Chart.js line chart
        monthly_leave_counts = defaultdict(lambda: defaultdict(int))
        all_leave_types = set()
        for row in leave_data_raw:
            month = row['month']
            leave_type = row['leave_type']
            count = row['count']
            monthly_leave_counts[month][leave_type] = count
            all_leave_types.add(leave_type)

        # Generate labels for all months in the current year
        months_labels = [f"{current_year}-{str(i).zfill(2)}" for i in range(1, 13)]

        datasets = []
        for leave_type in sorted(list(all_leave_types)):
            data_points = []
            for month_label in months_labels:
                data_points.append(monthly_leave_counts[month_label][leave_type])
            datasets.append({
                'label': leave_type,
                'data': data_points,
                'borderColor': '#' + ''.join([random.choice('0123456789ABCDEF') for j in range(6)]), # Dynamic color for each line
                'fill': False
            })
        leave_trends_data = {
            'labels': [datetime.strptime(m, '%Y-%m').strftime('%b') for m in months_labels], # Display month abbreviations
            'datasets': datasets
        }

        # 5. Application Statistics (Bar Chart and Table)
        # Menggabungkan data dari semua tabel aplikasi (cuti, izin, sppd, lembur)
        cursor.execute("""
            SELECT
                application_type,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN status = 'confirmed' THEN 1 ELSE 0 END) AS approved_count,
                SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count,
                COUNT(*) AS total_count
            FROM (
                -- Data Cuti
                SELECT 'Cuti' AS application_type, hrd_status AS status FROM leave_applications
                UNION ALL
                -- Data Izin
                SELECT 'Izin' AS application_type, hrd_status AS status FROM izin_applications
                UNION ALL
                -- Data SPPD
                SELECT 'SPPD' AS application_type, hrd_status AS status FROM sppd_applications
                UNION ALL
                -- Data Lembur
                SELECT 'Lembur' AS application_type, hrd_status AS status FROM lembur_applications
            ) AS combined_applications
            GROUP BY application_type
            ORDER BY application_type ASC
        """)
        raw_application_stats = cursor.fetchall()

        app_labels = [d['application_type'] for d in raw_application_stats]
        pending_counts = [d['pending_count'] for d in raw_application_stats]
        approved_counts = [d['approved_count'] for d in raw_application_stats]
        rejected_counts = [d['rejected_count'] for d in raw_application_stats]
        total_counts = [d['total_count'] for d in raw_application_stats]


        # Data for Bar Chart
        bar_chart_labels = app_labels
        bar_chart_datasets = [
            {
                'label': 'Pending',
                'backgroundColor': '#f6c23e', # Warning color
                'borderColor': '#f6c23e',
                'data': pending_counts
            },
            {
                'label': 'Approved',
                'backgroundColor': '#1cc88a', # Success color
                'borderColor': '#1cc88a',
                'data': approved_counts
            },
            {
                'label': 'Rejected',
                'backgroundColor': '#e74a3b', # Danger color
                'borderColor': '#e74a3b',
                'data': rejected_counts
            }
        ]

        # Data for Pie Chart (Total Applications)
        pie_chart_labels = ['Pending', 'Approved', 'Rejected']
        # Calculate total counts across all application types for the pie chart
        total_pending = sum(pending_counts)
        total_approved = sum(approved_counts)
        total_rejected = sum(rejected_counts)
        pie_chart_counts = [total_pending, total_approved, total_rejected]
        pie_chart_colors = ['#f6c23e', '#1cc88a', '#e74a3b']

        application_statistics_data = {
            'bar_chart': {
                'labels': bar_chart_labels,
                'datasets': bar_chart_datasets
            },
            'pie_chart': {
                'labels': pie_chart_labels,
                'counts': pie_chart_counts,
                'colors': pie_chart_colors
            },
            'table_data': raw_application_stats # Data mentah untuk tabel
        }

    except Error as e:
        print(f"ERROR reports: Error fetching data from MySQL: {e}")
        flash(f"Gagal memuat data laporan: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return render_template(f'{g.user["role"]}/report_page.html',
                           user=g.user,
                           current_user_display_name=g.current_user_display_name,
                           current_user_display_jabatan=g.current_user_display_jabatan,
                           employee_distribution_by_golongan=json.dumps(employee_distribution_by_golongan),
                           employee_distribution_by_department=json.dumps(employee_distribution_by_department),
                           employee_distribution_by_division=json.dumps(employee_distribution_by_division),
                           leave_trends_data=json.dumps(leave_trends_data),
                           application_statistics_data=json.dumps(application_statistics_data),
                           current_year=current_year,
                           css_version=css_version,
                           now=datetime.now())


# ------------------------------------------------------------------------------ #
# --- Rute Proyek ----
# ------------------------------------------------------------------------------ #
@app.route('/proyek')
@login_required
def proyek():
    return render_project_page()

# --- Rute Proyek (Tambahan untuk CRUD) ---
@app.route('/proyek/add', methods=['GET', 'POST'])
@login_required
def proyek_add():
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    all_employees = get_all_employees() # Ambil daftar semua karyawan (untuk pemimpin proyek)

    if request.method == 'POST':
        print("DEBUG: Menerima POST request untuk proyek_add.")
        project_id = str(uuid.uuid4())
        project_name = request.form['project_name']
        description = request.form.get('description', '')
        start_date_str = request.form['start_date']
        end_date_str = request.form.get('end_date')
        status = request.form['status']
        progress_percentage = request.form.get('progress_percentage', 0)

        # Kolom baru
        client_company = request.form.get('client_company', '')
        project_leader_id = request.form.get('project_leader_id')
        if project_leader_id == '': project_leader_id = None # Set ke None jika kosong
        budget = request.form.get('budget', 0.0)
        total_expenses = request.form.get('total_expenses', 0.0)
        estimated_duration_days = request.form.get('estimated_duration_days', 0)

        selected_members_ids_str = request.form.get('team_members', '')
        selected_members_ids = []
        if selected_members_ids_str:
            selected_members_ids = [mid.strip() for mid in selected_members_ids_str.split(',') if mid.strip()]

        print(f"DEBUG: Data Form - project_name: {project_name}, status: {status}, progress: {progress_percentage}, client_company: {client_company}, project_leader_id: {project_leader_id}, budget: {budget}, expenses: {total_expenses}, duration: {estimated_duration_days}, selected_members_ids: {selected_members_ids}")

        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None
            progress_percentage = int(progress_percentage)
            budget = float(budget)
            total_expenses = float(total_expenses)
            estimated_duration_days = int(estimated_duration_days)
            print(f"DEBUG: Tanggal & Angka dikonversi - start_date: {start_date}, end_date: {end_date}, budget: {budget}, expenses: {total_expenses}, duration: {estimated_duration_days}")
        except ValueError as e:
            print(f"ERROR: Gagal mengonversi data form (tanggal/angka): {e}")
            flash(f"Format data tidak valid: {e}", "danger")
            return render_template(f'{current_user_role}/proyek_add.html',
                                   user=current_user_data,
                                   current_user_display_name=current_user_display_name,
                                   current_user_display_jabatan=current_user_display_jabatan,
                                   all_employees=all_employees,
                                   css_version=css_version,
                                   now=datetime.now())


        conn = get_mysql_connection()
        if conn:
            try:
                cursor = conn.cursor()
                print("DEBUG: Memulai transaksi database.")
                conn.start_transaction()

                # 1. Masukkan data proyek utama (dengan kolom baru)
                insert_project_query = """
                    INSERT INTO projects (id, project_name, description, start_date, end_date, status, progress_percentage,
                                          client_company, project_leader_id, budget, total_expenses, estimated_duration_days)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                project_values = (project_id, project_name, description, start_date, end_date, status, progress_percentage,
                                  client_company, project_leader_id, budget, total_expenses, estimated_duration_days)
                print(f"DEBUG: Menjalankan kueri insert proyek: {insert_project_query} dengan nilai {project_values}")
                cursor.execute(insert_project_query, project_values)
                print("DEBUG: Proyek utama berhasil dimasukkan.")

                # 2. Masukkan anggota tim ke tabel project_members
                if selected_members_ids:
                    member_values = []
                    for employee_id in selected_members_ids:
                        member_values.append((project_id, employee_id, 'Anggota Proyek'))

                    insert_members_query = "INSERT INTO project_members (project_id, employee_id, role_in_project) VALUES (%s, %s, %s)"
                    print(f"DEBUG: Menjalankan kueri insert anggota tim: {insert_members_query} dengan nilai {member_values}")
                    cursor.executemany(insert_members_query, member_values)
                    print("DEBUG: Anggota tim berhasil dimasukkan.")
                else:
                    print("DEBUG: Tidak ada anggota tim yang dipilih.")

                conn.commit()
                print("DEBUG: Transaksi database berhasil di-commit. Mengalihkan...")
                flash('Proyek baru berhasil ditambahkan!', 'success')
                return redirect(url_for('proyek'))
            except Error as e:
                conn.rollback()
                print(f"ERROR: Terjadi kesalahan database saat menambahkan proyek: {e}")
                flash(f"Gagal menambahkan proyek: {e}", "danger")
            finally:
                if conn:
                    conn.close()
        else:
            print("ERROR: Koneksi database gagal saat mencoba menambah proyek.")
            flash('Koneksi database gagal.', 'danger')

    print("DEBUG: Merender ulang halaman proyek_add.")
    return render_template(f'{current_user_role}/proyek_add.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           all_employees=all_employees, # Teruskan daftar karyawan untuk pemimpin proyek
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/detail/<project_id>')
@login_required
def proyek_detail(project_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    project = None
    project_members = []
    project_tasks = []
    project_files = []
    activity_logs = []
    all_project_task_files = []

    conn = None
    try:
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('proyek'))

        cursor = conn.cursor(dictionary=True)

        # Ambil detail proyek utama
        cursor.execute("""
            SELECT p.id, p.project_name, p.description, p.start_date, p.end_date, p.status, p.progress_percentage,
                   p.client_company, p.project_leader_id, p.budget, p.total_expenses, p.estimated_duration_days,
                   e.name AS project_leader_name,
                   e.profile_pic_url AS project_leader_profile_pic_url, -- Ambil profile_pic_url pemimpin proyek
                   e.gender AS project_leader_gender -- Ambil gender pemimpin proyek
            FROM projects p
            LEFT JOIN employees e ON p.project_leader_id = e.id
            WHERE p.id = %s
        """, (project_id,))
        project = cursor.fetchone()

        if not project:
            flash('Proyek tidak ditemukan.', 'danger')
            return redirect(url_for('proyek'))

        # Format tanggal untuk tampilan
        project['start_date_formatted'] = project['start_date'].strftime('%d %B %Y') if project['start_date'] else 'N/A'
        project['end_date_formatted'] = project['end_date'].strftime('%d %B %Y') if project['end_date'] else 'N/A'

        # Format mata uang
        project['budget_formatted'] = f"Rp {project['budget']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        project['total_expenses_formatted'] = f"Rp {project['total_expenses']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        # NEW: Proses foto profil pemimpin proyek
        project['project_leader_profile_pic_url'] = get_profile_picture_url(
            project.get('project_leader_profile_pic_url'),
            project.get('project_leader_gender')
        )

        # Ambil anggota tim proyek (pastikan gender diambil)
        cursor.execute("""
            SELECT e.id AS employee_id, e.name AS employee_name, e.profile_pic_url, e.gender, pm.role_in_project
            FROM project_members pm
            JOIN employees e ON pm.employee_id = e.id
            WHERE pm.project_id = %s
            ORDER BY e.name ASC
        """, (project_id,))
        raw_project_members = cursor.fetchall()
        for member in raw_project_members:
            # Tambahkan profile_picture_url yang sudah diproses
            member['profile_picture_url'] = get_profile_picture_url(member.get('profile_pic_url'), member.get('gender'))
            project_members.append(member)


        # Ambil tugas-tugas untuk proyek ini
        project_tasks = get_project_tasks(project_id)

        # Ambil file-file proyek (level proyek)
        cursor.execute("""
            SELECT pf.id, pf.file_name, pf.file_path, pf.file_type, pf.file_size, pf.uploaded_at, u.username AS uploaded_by_username
            FROM project_files pf
            LEFT JOIN users u ON pf.uploaded_by = u.id
            WHERE pf.project_id = %s
            ORDER BY pf.uploaded_at DESC
        """, (project_id,))
        raw_project_files = cursor.fetchall()
        for f in raw_project_files:
            f['uploaded_at_formatted'] = f['uploaded_at'].strftime('%d %b %Y %H:%M')
            f['file_size_formatted'] = f"{f['file_size'] / (1024 * 1024):.2f} MB" if f['file_size'] > (1024 * 1024) else f"{f['file_size'] / 1024:.2f} KB"
            project_files.append(f)

        # Ambil log aktivitas/komentar proyek
        cursor.execute("""
            SELECT pal.id, pal.activity_type, pal.description, pal.created_at, u.username AS user_username
            FROM project_activity_logs pal
            LEFT JOIN users u ON pal.user_id = u.id
            WHERE pal.project_id = %s
            ORDER BY pal.created_at DESC
        """, (project_id,))
        raw_activity_logs = cursor.fetchall()
        for log in raw_activity_logs:
            log['created_at_formatted'] = log['created_at'].strftime('%d %b %Y %H:%M')
            activity_logs.append(log)

        # Ambil SEMUA file tugas yang terkait dengan proyek ini
        cursor.execute("""
            SELECT tf.id, tf.task_id, t.task_name, tf.file_name, tf.file_path, tf.file_type, tf.file_size, tf.uploaded_at, u.username AS uploaded_by_username
            FROM task_files tf
            JOIN tasks t ON tf.task_id = t.id
            LEFT JOIN users u ON tf.uploaded_by = u.id
            WHERE t.project_id = %s
            ORDER BY tf.uploaded_at DESC
        """, (project_id,))
        raw_all_project_task_files = cursor.fetchall()
        for f in raw_all_project_task_files:
            f['uploaded_at_formatted'] = f['uploaded_at'].strftime('%d %b %Y %H:%M')
            f['file_size_formatted'] = f"{f['file_size'] / (1024 * 1024):.2f} MB" if f['file_size'] > (1024 * 1024) else f"{f['file_size'] / 1024:.2f} KB"
            all_project_task_files.append(f)


        # print(f"DEBUG: Data proyek detail: {project}")
        # print(f"DEBUG: Anggota tim proyek detail: {project_members}")
        # print(f"DEBUG: Tugas-tugas proyek: {project_tasks}")
        # print(f"DEBUG: File-file proyek: {project_files}")
        # print(f"DEBUG: Log aktivitas proyek: {activity_logs}")
        # print(f"DEBUG: Semua file tugas proyek: {all_project_task_files}")

    except Error as e:
        print(f"ERROR proyek_detail: Terjadi kesalahan database: {e}")
        flash(f"Gagal memuat detail proyek: {e}", "danger")
        return redirect(url_for('proyek'))
    finally:
        if conn and conn.is_connected():
            # print("DEBUG: Menutup koneksi database.")
            conn.close()

    return render_template(f'{current_user_role}/proyek_detail.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           project=project,
                           project_members=project_members,
                           project_tasks=project_tasks,
                           project_files=project_files,
                           activity_logs=activity_logs,
                           all_project_task_files=all_project_task_files,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/add_activity/<project_id>', methods=['POST'])
@login_required
def proyek_add_activity(project_id):
    if 'comment_text' not in request.form or not request.form['comment_text'].strip():
        flash('Komentar tidak boleh kosong.', 'danger')
        return redirect(url_for('proyek_detail', project_id=project_id))

    comment_text = request.form['comment_text'].strip()
    user_id = g.user['id'] # Pengguna yang sedang login

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek_detail', project_id=project_id))

    try:
        cursor = conn.cursor()
        insert_log_query = """
            INSERT INTO project_activity_logs (id, project_id, user_id, activity_type, description)
            VALUES (%s, %s, %s, %s, %s)
        """
        log_id = str(uuid.uuid4())

        cursor.execute(insert_log_query, (log_id, project_id, user_id, 'Comment', comment_text))
        conn.commit()
        flash('Komentar berhasil ditambahkan!', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR proyek_add_activity: Gagal menambahkan log aktivitas: {e}")
        flash(f"Gagal menambahkan komentar: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return redirect(url_for('proyek_detail', project_id=project_id))

@app.route('/proyek/file/upload/<project_id>', methods=['POST'])
@login_required
def proyek_file_upload(project_id):
    if 'file' not in request.files:
        flash('Tidak ada file yang dipilih.', 'danger')
        return redirect(url_for('proyek_detail', project_id=project_id))

    file = request.files['file']
    if file.filename == '':
        flash('Tidak ada file yang dipilih.', 'danger')
        return redirect(url_for('proyek_detail', project_id=project_id))

    if file and allowed_file(file.filename):
        try:
            filename = secure_filename(file.filename)
            # Tambahkan UUID ke nama file untuk menghindari duplikasi
            unique_filename = str(uuid.uuid4()) + '_' + filename
            file_path_on_server = os.path.join(app.config['UPLOAD_FOLDER_PROJECT_FILES'], unique_filename)
            file.save(file_path_on_server)

            # Dapatkan ukuran file
            file_size = os.path.getsize(file_path_on_server)

            conn = get_mysql_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    insert_file_query = """
                        INSERT INTO project_files (id, project_id, file_name, file_path, file_type, file_size, uploaded_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """
                    file_id = str(uuid.uuid4())
                    uploaded_by_user_id = g.user['id'] # ID pengguna yang sedang login

                    cursor.execute(insert_file_query, (file_id, project_id, filename, unique_filename, file.content_type, file_size, uploaded_by_user_id))
                    conn.commit()
                    flash('File berhasil diunggah!', 'success')
                except Error as e:
                    conn.rollback()
                    print(f"ERROR proyek_file_upload: Gagal menyimpan metadata file ke database: {e}")
                    flash(f"Gagal mengunggah file: {e}", "danger")
                    # Hapus file yang sudah diunggah jika gagal menyimpan metadata
                    if os.path.exists(file_path_on_server):
                        os.remove(file_path_on_server)
                finally:
                    if conn:
                        conn.close()
            else:
                flash('Koneksi database gagal.', 'danger')
                if os.path.exists(file_path_on_server):
                    os.remove(file_path_on_server)
        except Exception as e:
            print(f"ERROR proyek_file_upload: Terjadi kesalahan saat mengunggah file: {e}")
            flash(f"Terjadi kesalahan saat mengunggah file: {e}", "danger")
    else:
        flash('Tipe file tidak diizinkan.', 'danger')

    return redirect(url_for('proyek_detail', project_id=project_id))

@app.route('/proyek/file/download/<file_id>')
@login_required
def proyek_file_download(file_id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek')) # Fallback jika koneksi gagal

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT project_id, file_name, file_path FROM project_files WHERE id = %s", (file_id,))
        file_info = cursor.fetchone()

        if file_info:
            directory = app.config['UPLOAD_FOLDER_PROJECT_FILES']
            filename = file_info['file_path'] # Nama file yang disimpan di server
            original_filename = file_info['file_name'] # Nama asli file

            # send_from_directory akan secara otomatis menangani tipe MIME
            return send_from_directory(directory, filename, as_attachment=True, download_name=original_filename)
        else:
            flash('File tidak ditemukan.', 'danger')
            return redirect(request.referrer or url_for('proyek')) # Kembali ke halaman sebelumnya atau daftar proyek
    except Error as e:
        print(f"ERROR proyek_file_download: Gagal mengambil info file: {e}")
        flash(f"Gagal mengunduh file: {e}", "danger")
        return redirect(request.referrer or url_for('proyek'))
    finally:
        if conn:
            conn.close()

@app.route('/proyek/file/delete/<file_id>', methods=['POST'])
@login_required
def proyek_file_delete(file_id):
    project_id = None
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek'))

    try:
        cursor = conn.cursor(dictionary=True)

        # Ambil info file sebelum dihapus untuk mendapatkan project_id dan file_path
        cursor.execute("SELECT project_id, file_path FROM project_files WHERE id = %s", (file_id,))
        file_info = cursor.fetchone()

        if file_info:
            project_id = file_info['project_id']
            file_path_on_server = os.path.join(app.config['UPLOAD_FOLDER_PROJECT_FILES'], file_info['file_path'])

            # Hapus entri dari database
            cursor.execute("DELETE FROM project_files WHERE id = %s", (file_id,))
            conn.commit()

            # Hapus file fisik dari server
            if os.path.exists(file_path_on_server):
                os.remove(file_path_on_server)
                print(f"DEBUG: File fisik dihapus: {file_path_on_server}")
            else:
                print(f"DEBUG: File fisik tidak ditemukan di path: {file_path_on_server}")

            flash('File berhasil dihapus!', 'success')
        else:
            flash('File tidak ditemukan.', 'danger')
    except Error as e:
        conn.rollback()
        print(f"ERROR proyek_file_delete: Gagal menghapus file: {e}")
        flash(f"Gagal menghapus file: {e}", "danger")
    finally:
        if conn:
            conn.close()

    # Redirect kembali ke halaman detail proyek
    return redirect(url_for('proyek_detail', project_id=project_id if project_id else ''))

@app.route('/proyek/task/add/<project_id>', methods=['GET', 'POST'])
@login_required
def proyek_task_add(project_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    project_members = []
    project_name = "Proyek Tidak Ditemukan"
    other_tasks_in_project = [] # Daftar tugas lain dalam proyek yang sama

    conn = None
    try:
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('proyek'))

        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT project_name FROM projects WHERE id = %s", (project_id,))
        project_info = cursor.fetchone()
        if project_info:
            project_name = project_info['project_name']

        cursor.execute("""
            SELECT e.id AS employee_id, e.name AS employee_name
            FROM project_members pm
            JOIN employees e ON pm.employee_id = e.id
            WHERE pm.project_id = %s
            ORDER BY e.name ASC
        """, (project_id,))
        project_members = cursor.fetchall()

        # Ambil tugas-tugas lain dalam proyek yang sama untuk pilihan tugas induk
        cursor.execute("SELECT id, task_name FROM tasks WHERE project_id = %s ORDER BY task_name ASC", (project_id,))
        other_tasks_in_project = cursor.fetchall()

        if request.method == 'POST':
            print(f"DEBUG: Menerima POST request untuk proyek_task_add pada proyek ID: {project_id}")
            task_id = str(uuid.uuid4())
            task_name = request.form['task_name']
            description = request.form.get('description', '')
            assigned_to = request.form.get('assigned_to')
            if assigned_to == '':
                assigned_to = None

            due_date_str = request.form.get('due_date')
            status = request.form.get('status', 'To Do')
            priority = request.form.get('priority', 'Normal')
            parent_task_id = request.form.get('parent_task_id') # Ambil parent_task_id
            if parent_task_id == '': # Jika tidak dipilih, set ke None
                parent_task_id = None

            due_date = datetime.strptime(due_date_str, '%Y-%m-%d').date() if due_date_str else None

            insert_task_query = """
                INSERT INTO tasks (id, project_id, task_name, description, assigned_to, due_date, status, priority, parent_task_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            task_values = (task_id, project_id, task_name, description, assigned_to, due_date, status, priority, parent_task_id)
            print(f"DEBUG: Menjalankan kueri insert tugas: {insert_task_query} dengan nilai {task_values}")
            cursor.execute(insert_task_query, task_values)
            conn.commit()
            update_project_progress(project_id)
            flash('Tugas baru berhasil ditambahkan!', 'success')
            return redirect(url_for('proyek_detail', project_id=project_id))

    except Error as e:
        if conn and conn.is_connected() and conn.in_transaction:
            conn.rollback()
        print(f"ERROR proyek_task_add: Gagal menambahkan tugas baru: {e}")
        flash(f"Gagal menambahkan tugas: {e}", "danger")
    finally:
        if conn and conn.is_connected():
            conn.close()

    return render_template(f'{current_user_role}/proyek_task_add.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           project_id=project_id,
                           project_name=project_name,
                           project_members=project_members,
                           other_tasks_in_project=other_tasks_in_project, # Teruskan tugas lain
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/task/edit/<task_id>', methods=['GET', 'POST'])
@login_required
def proyek_task_edit(task_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    task = None
    project_id = None
    project_name = "Proyek Tidak Ditemukan"
    project_members = []
    other_tasks_in_project = [] # Daftar tugas lain dalam proyek yang sama

    conn = None
    try:
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('proyek'))

        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            print(f"DEBUG: Menerima POST request untuk proyek_task_edit ID: {task_id}")
            task_name = request.form['task_name']
            description = request.form.get('description', '')
            assigned_to = request.form.get('assigned_to')
            if assigned_to == '':
                assigned_to = None
            due_date_str = request.form.get('due_date')
            status = request.form.get('status', 'To Do')
            priority = request.form.get('priority', 'Normal')
            parent_task_id = request.form.get('parent_task_id') # Ambil parent_task_id
            if parent_task_id == '':
                parent_task_id = None

            cursor.execute("SELECT project_id FROM tasks WHERE id = %s", (task_id,))
            task_info = cursor.fetchone()
            if task_info:
                project_id = task_info['project_id']
            else:
                flash('Tugas tidak ditemukan.', 'danger')
                return redirect(url_for('proyek'))

            try:
                due_date = datetime.strptime(due_date_str, '%Y-%m-%d').date() if due_date_str else None
                print(f"DEBUG: Data Form - task_name: {task_name}, assigned_to: {assigned_to}, status: {status}, priority: {priority}, parent_task_id: {parent_task_id}")
            except ValueError as e:
                print(f"ERROR: Gagal mengonversi tanggal tugas: {e}")
                flash(f"Format tanggal tidak valid: {e}", "danger")
                if conn and conn.is_connected() and conn.in_transaction:
                    conn.rollback()

                cursor.execute("SELECT id, project_id, task_name, description, assigned_to, due_date, status, priority, parent_task_id FROM tasks WHERE id = %s", (task_id,))
                task = cursor.fetchone()
                if task:
                    task['due_date_formatted'] = task['due_date'].strftime('%Y-%m-%d') if task['due_date'] else ''
                    project_id = task['project_id']
                    cursor.execute("SELECT project_name FROM projects WHERE id = %s", (project_id,))
                    project_info = cursor.fetchone()
                    if project_info:
                        project_name = project_info['project_name']
                    cursor.execute("""
                        SELECT e.id AS employee_id, e.name AS employee_name
                        FROM project_members pm
                        JOIN employees e ON pm.project_id = %s AND pm.employee_id = e.id
                        ORDER BY e.name ASC
                    """, (project_id,))
                    project_members = cursor.fetchall()
                    # Ambil tugas lain (kecuali tugas yang sedang diedit)
                    cursor.execute("SELECT id, task_name FROM tasks WHERE project_id = %s AND id != %s ORDER BY task_name ASC", (project_id, task_id))
                    other_tasks_in_project = cursor.fetchall()


                return render_template(f'{current_user_role}/proyek_task_edit.html',
                                       user=current_user_data,
                                       current_user_display_name=current_user_display_name,
                                       current_user_display_jabatan=current_user_display_jabatan,
                                       task=task,
                                       project_id=project_id,
                                       project_name=project_name,
                                       project_members=project_members,
                                       other_tasks_in_project=other_tasks_in_project, # Teruskan tugas lain
                                       css_version=css_version,
                                       now=datetime.now())

            if not conn.in_transaction:
                conn.start_transaction()
                print("DEBUG: Transaksi database dimulai.")
            else:
                print("DEBUG: Transaksi sudah berjalan, tidak memulai yang baru.")

            # Update data tugas (dengan prioritas dan parent_task_id)
            update_task_query = """
                UPDATE tasks
                SET task_name = %s, description = %s, assigned_to = %s, due_date = %s, status = %s, priority = %s, parent_task_id = %s
                WHERE id = %s
            """
            task_values = (task_name, description, assigned_to, due_date, status, priority, parent_task_id, task_id)
            print(f"DEBUG: Menjalankan kueri update tugas: {update_task_query} dengan nilai {task_values}")
            cursor.execute(update_task_query, task_values)
            print("DEBUG: Tugas berhasil diupdate.")

            conn.commit()
            update_project_progress(project_id)
            print("DEBUG: Transaksi database berhasil di-commit. Mengalihkan...")
            flash('Tugas berhasil diperbarui!', 'success')
            return redirect(url_for('proyek_detail', project_id=project_id))

        else: # request.method == 'GET'
            cursor.execute("SELECT id, project_id, task_name, description, assigned_to, due_date, status, priority, parent_task_id FROM tasks WHERE id = %s", (task_id,))
            task = cursor.fetchone()

            if not task:
                flash('Tugas tidak ditemukan.', 'danger')
                return redirect(url_for('proyek'))

            project_id = task['project_id']
            cursor.execute("SELECT project_name FROM projects WHERE id = %s", (project_id,))
            project_info = cursor.fetchone()
            if project_info:
                project_name = project_info['project_name']

            task['due_date_formatted'] = task['due_date'].strftime('%Y-%m-%d') if task['due_date'] else ''

            cursor.execute("""
                SELECT e.id AS employee_id, e.name AS employee_name
                FROM project_members pm
                JOIN employees e ON pm.project_id = %s AND pm.employee_id = e.id
                ORDER BY e.name ASC
            """, (project_id,))
            project_members = cursor.fetchall()

            # Ambil tugas-tugas lain dalam proyek yang sama (kecuali tugas yang sedang diedit)
            cursor.execute("SELECT id, task_name FROM tasks WHERE project_id = %s AND id != %s ORDER BY task_name ASC", (project_id, task_id))
            other_tasks_in_project = cursor.fetchall()


            print(f"DEBUG: Data tugas untuk edit: {task}")
            print(f"DEBUG: Anggota tim proyek untuk tugas: {project_members}")
            print(f"DEBUG: Tugas lain dalam proyek: {other_tasks_in_project}")

    except Error as e:
        if conn and conn.is_connected() and conn.in_transaction:
            conn.rollback()
            print("DEBUG: Transaksi di-rollback karena error.")
        print(f"ERROR proyek_task_edit: Terjadi kesalahan database: {e}")
        flash(f"Gagal memuat atau memperbarui tugas: {e}", "danger")
        return redirect(url_for('proyek_detail', project_id=project_id if project_id else ''))

    finally:
        if conn and conn.is_connected():
            print("DEBUG: Menutup koneksi database.")
            conn.close()

    return render_template(f'{current_user_role}/proyek_task_edit.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           task=task,
                           project_id=project_id,
                           project_name=project_name,
                           project_members=project_members,
                           other_tasks_in_project=other_tasks_in_project, # Teruskan tugas lain
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/task/detail/<task_id>')
@login_required
def proyek_task_detail(task_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    task = None
    project_id = None
    project_name = "Proyek Tidak Ditemukan"
    task_activity_logs = []
    parent_task_name = "N/A"
    child_tasks = []
    task_files = [] # Inisialisasi daftar file tugas

    conn = None
    try:
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('proyek'))

        cursor = conn.cursor(dictionary=True)

        # Ambil detail tugas, termasuk parent_task_id
        cursor.execute("""
            SELECT t.id, t.project_id, t.task_name, t.description, t.assigned_to, e.name AS assigned_to_name, t.due_date, t.status, t.priority,
                   t.created_at, t.updated_at, t.parent_task_id
            FROM tasks t
            LEFT JOIN employees e ON t.assigned_to = e.id
            WHERE t.id = %s
        """, (task_id,))
        task = cursor.fetchone()

        if not task:
            flash('Tugas tidak ditemukan.', 'danger')
            return redirect(url_for('proyek'))

        project_id = task['project_id']

        cursor.execute("SELECT project_name FROM projects WHERE id = %s", (project_id,))
        project_info = cursor.fetchone()
        if project_info:
            project_name = project_info['project_name']

        # Format tanggal untuk tampilan
        task['due_date_formatted'] = task['due_date'].strftime('%d %B %Y') if task['due_date'] else 'N/A'
        task['created_at_formatted'] = task['created_at'].strftime('%d %b %Y %H:%M')
        task['updated_at_formatted'] = task['updated_at'].strftime('%d %b %Y %H:%M') if task['updated_at'] else 'N/A'

        # Jika ada parent_task_id, ambil nama tugas induknya
        if task['parent_task_id']:
            cursor.execute("SELECT task_name FROM tasks WHERE id = %s", (task['parent_task_id'],))
            parent_info = cursor.fetchone()
            if parent_info:
                parent_task_name = parent_info['task_name']

        # Ambil daftar tugas anak dari tugas ini
        cursor.execute("SELECT id, task_name, status FROM tasks WHERE parent_task_id = %s ORDER BY task_name ASC", (task_id,))
        child_tasks = cursor.fetchall()
        for child in child_tasks:
            child['detail_url'] = url_for('proyek_task_detail', task_id=child['id'])


        # Ambil log aktivitas/komentar untuk tugas ini
        cursor.execute("""
            SELECT tal.id, tal.activity_type, tal.description, tal.created_at, u.username AS user_username
            FROM task_activity_logs tal
            LEFT JOIN users u ON tal.user_id = u.id
            WHERE tal.task_id = %s
            ORDER BY tal.created_at DESC
        """, (task_id,))
        raw_task_activity_logs = cursor.fetchall()
        for log in raw_task_activity_logs:
            log['created_at_formatted'] = log['created_at'].strftime('%d %b %Y %H:%M')
            task_activity_logs.append(log)

        # Ambil file-file untuk tugas ini (BARU)
        cursor.execute("""
            SELECT tf.id, tf.file_name, tf.file_path, tf.file_type, tf.file_size, tf.uploaded_at, u.username AS uploaded_by_username
            FROM task_files tf
            LEFT JOIN users u ON tf.uploaded_by = u.id
            WHERE tf.task_id = %s
            ORDER BY tf.uploaded_at DESC
        """, (task_id,))
        raw_task_files = cursor.fetchall()
        for f in raw_task_files:
            f['uploaded_at_formatted'] = f['uploaded_at'].strftime('%d %b %Y %H:%M')
            f['file_size_formatted'] = f"{f['file_size'] / (1024 * 1024):.2f} MB" if f['file_size'] > (1024 * 1024) else f"{f['file_size'] / 1024:.2f} KB"
            task_files.append(f)


        print(f"DEBUG: Data tugas detail: {task}")
        print(f"DEBUG: Log aktivitas tugas: {task_activity_logs}")
        print(f"DEBUG: Nama tugas induk: {parent_task_name}")
        print(f"DEBUG: Tugas anak: {child_tasks}")
        print(f"DEBUG: File tugas: {task_files}")

    except Error as e:
        print(f"ERROR proyek_task_detail: Terjadi kesalahan database: {e}")
        flash(f"Gagal memuat detail tugas: {e}", "danger")
        return redirect(url_for('proyek_detail', project_id=project_id if project_id else ''))
    finally:
        if conn and conn.is_connected():
            print("DEBUG: Menutup koneksi database.")
            conn.close()

    return render_template(f'{current_user_role}/proyek_task_detail.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           task=task,
                           project_id=project_id,
                           project_name=project_name,
                           task_activity_logs=task_activity_logs,
                           parent_task_name=parent_task_name,
                           child_tasks=child_tasks,
                           task_files=task_files, # Teruskan daftar file tugas ke template
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/task/add_activity/<task_id>', methods=['POST'])
@login_required
def proyek_task_add_activity(task_id):
    if 'comment_text' not in request.form or not request.form['comment_text'].strip():
        flash('Komentar tidak boleh kosong.', 'danger')
        return redirect(url_for('proyek_task_detail', task_id=task_id))

    comment_text = request.form['comment_text'].strip()
    user_id = g.user['id'] # Pengguna yang sedang login

    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek_task_detail', task_id=task_id))

    try:
        cursor = conn.cursor()
        insert_log_query = """
            INSERT INTO task_activity_logs (id, task_id, user_id, activity_type, description)
            VALUES (%s, %s, %s, %s, %s)
        """
        log_id = str(uuid.uuid4())

        cursor.execute(insert_log_query, (log_id, task_id, user_id, 'Comment', comment_text))
        conn.commit()
        flash('Komentar tugas berhasil ditambahkan!', 'success')
    except Error as e:
        conn.rollback()
        print(f"ERROR proyek_task_add_activity: Gagal menambahkan log aktivitas tugas: {e}")
        flash(f"Gagal menambahkan komentar tugas: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return redirect(url_for('proyek_task_detail', task_id=task_id))

@app.route('/proyek/task/file/upload/<task_id>', methods=['POST'])
@login_required
def proyek_task_file_upload(task_id):
    if 'file' not in request.files:
        flash('Tidak ada file yang dipilih.', 'danger')
        return redirect(url_for('proyek_task_detail', task_id=task_id))

    file = request.files['file']
    if file.filename == '':
        flash('Tidak ada file yang dipilih.', 'danger')
        return redirect(url_for('proyek_task_detail', task_id=task_id))

    if file and allowed_file(file.filename):
        try:
            filename = secure_filename(file.filename)
            unique_filename = str(uuid.uuid4()) + '_' + filename
            file_path_on_server = os.path.join(app.config['UPLOAD_FOLDER_TASK_FILES'], unique_filename)
            file.save(file_path_on_server)

            file_size = os.path.getsize(file_path_on_server)

            conn = get_mysql_connection()
            if conn:
                try:
                    cursor = conn.cursor()
                    insert_file_query = """
                        INSERT INTO task_files (id, task_id, file_name, file_path, file_type, file_size, uploaded_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """
                    file_id = str(uuid.uuid4())
                    uploaded_by_user_id = g.user['id']

                    cursor.execute(insert_file_query, (file_id, task_id, filename, unique_filename, file.content_type, file_size, uploaded_by_user_id))
                    conn.commit()
                    flash('File tugas berhasil diunggah!', 'success')
                except Error as e:
                    conn.rollback()
                    print(f"ERROR proyek_task_file_upload: Gagal menyimpan metadata file tugas ke database: {e}")
                    flash(f"Gagal mengunggah file tugas: {e}", "danger")
                    if os.path.exists(file_path_on_server):
                        os.remove(file_path_on_server)
                finally:
                    if conn:
                        conn.close()
            else:
                flash('Koneksi database gagal.', 'danger')
                if os.path.exists(file_path_on_server):
                    os.remove(file_path_on_server)
        except Exception as e:
            print(f"ERROR proyek_task_file_upload: Terjadi kesalahan saat mengunggah file tugas: {e}")
            flash(f"Terjadi kesalahan saat mengunggah file tugas: {e}", "danger")
    else:
        flash('Tipe file tidak diizinkan.', 'danger')

    return redirect(url_for('proyek_task_detail', task_id=task_id))

@app.route('/proyek/task/file/download/<file_id>')
@login_required
def proyek_task_file_download(file_id):
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek'))

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT task_id, file_name, file_path FROM task_files WHERE id = %s", (file_id,))
        file_info = cursor.fetchone()

        if file_info:
            directory = app.config['UPLOAD_FOLDER_TASK_FILES']
            filename = file_info['file_path']
            original_filename = file_info['file_name']

            return send_from_directory(directory, filename, as_attachment=True, download_name=original_filename)
        else:
            flash('File tugas tidak ditemukan.', 'danger')
            return redirect(request.referrer or url_for('proyek'))
    except Error as e:
        print(f"ERROR proyek_task_file_download: Gagal mengambil info file tugas: {e}")
        flash(f"Gagal mengunduh file tugas: {e}", "danger")
        return redirect(request.referrer or url_for('proyek'))
    finally:
        if conn:
            conn.close()

@app.route('/proyek/task/file/delete/<file_id>', methods=['POST'])
@login_required
def proyek_task_file_delete(file_id):
    task_id = None
    conn = get_mysql_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('proyek'))

    try:
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT task_id, file_path FROM task_files WHERE id = %s", (file_id,))
        file_info = cursor.fetchone()

        if file_info:
            task_id = file_info['task_id']
            file_path_on_server = os.path.join(app.config['UPLOAD_FOLDER_TASK_FILES'], file_info['file_path'])

            cursor.execute("DELETE FROM task_files WHERE id = %s", (file_id,))
            conn.commit()

            if os.path.exists(file_path_on_server):
                os.remove(file_path_on_server)
                print(f"DEBUG: File tugas fisik dihapus: {file_path_on_server}")
            else:
                print(f"DEBUG: File tugas fisik tidak ditemukan di path: {file_path_on_server}")

            flash('File tugas berhasil dihapus!', 'success')
        else:
            flash('File tugas tidak ditemukan.', 'danger')
    except Error as e:
        conn.rollback()
        print(f"ERROR proyek_task_file_delete: Gagal menghapus file tugas: {e}")
        flash(f"Gagal menghapus file tugas: {e}", "danger")
    finally:
        if conn:
            conn.close()

    return redirect(url_for('proyek_task_detail', task_id=task_id if task_id else ''))

@app.route('/proyek/task/delete/<task_id>', methods=['POST'])
@login_required
def proyek_task_delete(task_id):
    project_id = None # Inisialisasi project_id
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor()
            # Ambil project_id dari tugas sebelum dihapus
            cursor.execute("SELECT project_id FROM tasks WHERE id = %s", (task_id,))
            task_info = cursor.fetchone()
            if task_info:
                project_id = task_info[0] # Ambil project_id dari hasil query

            cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
            conn.commit()
            flash('Tugas berhasil dihapus!', 'success')
        except Error as e:
            print(f"ERROR proyek_task_delete: Gagal menghapus tugas: {e}")
            flash(f"Gagal menghapus tugas: {e}", "danger")
        finally:
            if conn:
                conn.close()

    if project_id:
        return redirect(url_for('proyek_detail', project_id=project_id)) # Redirect ke detail proyek yang benar
    else:
        return redirect(url_for('proyek')) # Fallback ke daftar proyek jika project_id tidak ditemukan

@app.route('/proyek/edit/<project_id>', methods=['GET', 'POST'])
@login_required
def proyek_edit(project_id):
    current_user_data = g.user
    current_user_display_name = g.current_user_display_name
    current_user_display_jabatan = g.current_user_display_jabatan
    current_user_role = current_user_data.get('role')

    project = None
    selected_members_ids = []
    all_employees = get_all_employees() # Ambil daftar semua karyawan (untuk pemimpin proyek)

    conn = None
    try:
        conn = get_mysql_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return redirect(url_for('proyek'))

        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            print(f"DEBUG: Menerima POST request untuk proyek_edit ID: {project_id}")
            project_name = request.form['project_name']
            description = request.form.get('description', '')
            start_date_str = request.form['start_date']
            end_date_str = request.form.get('end_date')
            status = request.form['status']
            progress_percentage = request.form.get('progress_percentage', 0)

            # Kolom baru
            client_company = request.form.get('client_company', '')
            project_leader_id = request.form.get('project_leader_id')
            if project_leader_id == '': project_leader_id = None
            budget = request.form.get('budget', 0.0)
            total_expenses = request.form.get('total_expenses', 0.0)
            estimated_duration_days = request.form.get('estimated_duration_days', 0)

            selected_members_ids_str = request.form.get('team_members', '')
            selected_members_ids = []
            if selected_members_ids_str:
                selected_members_ids = [mid.strip() for mid in selected_members_ids_str.split(',') if mid.strip()]

            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date() if end_date_str else None
                progress_percentage = int(progress_percentage)
                budget = float(budget)
                total_expenses = float(total_expenses)
                estimated_duration_days = int(estimated_duration_days)
                print(f"DEBUG: Data Form - project_name: {project_name}, status: {status}, progress: {progress_percentage}, client_company: {client_company}, project_leader_id: {project_leader_id}, budget: {budget}, expenses: {total_expenses}, duration: {estimated_duration_days}, selected_members_ids: {selected_members_ids}")
            except ValueError as e:
                print(f"ERROR: Gagal mengonversi data form (tanggal/angka): {e}")
                flash(f"Format data tidak valid: {e}", "danger")
                if conn and conn.is_connected() and conn.in_transaction:
                    conn.rollback()

                # Ambil kembali data proyek untuk mengisi ulang form
                cursor.execute("""
                    SELECT id, project_name, description, start_date, end_date, status, progress_percentage,
                           client_company, project_leader_id, budget, total_expenses, estimated_duration_days
                    FROM projects WHERE id = %s
                """, (project_id,))
                project = cursor.fetchone()
                if project:
                    project['start_date_formatted'] = project['start_date'].strftime('%Y-%m-%d') if project['start_date'] else ''
                    project['end_date_formatted'] = project['end_date'].strftime('%Y-%m-%d') if project['end_date'] else ''

                cursor.execute("""
                    SELECT e.id AS employee_id, e.name AS employee_name
                    FROM project_members pm
                    JOIN employees e ON pm.project_id = %s AND pm.employee_id = e.id
                    ORDER BY e.name ASC
                """, (project_id,))
                project_current_members = cursor.fetchall()
                selected_members_ids = [m['employee_id'] for m in project_current_members]

                return render_template(f'{current_user_role}/proyek_edit.html',
                                       user=current_user_data,
                                       current_user_display_name=current_user_display_name,
                                       current_user_display_jabatan=current_user_display_jabatan,
                                       project=project,
                                       all_employees=all_employees,
                                       selected_members_ids=selected_members_ids,
                                       css_version=css_version,
                                       now=datetime.now())

            if not conn.in_transaction:
                conn.start_transaction()
                print("DEBUG: Transaksi database dimulai.")
            else:
                print("DEBUG: Transaksi sudah berjalan, tidak memulai yang baru.")

            # 1. Update data proyek utama (dengan kolom baru)
            update_project_query = """
                UPDATE projects
                SET project_name = %s, description = %s, start_date = %s, end_date = %s, status = %s, progress_percentage = %s,
                    client_company = %s, project_leader_id = %s, budget = %s, total_expenses = %s, estimated_duration_days = %s
                WHERE id = %s
            """
            project_values = (project_name, description, start_date, end_date, status, progress_percentage,
                              client_company, project_leader_id, budget, total_expenses, estimated_duration_days, project_id)
            print(f"DEBUG: Menjalankan kueri update proyek: {update_project_query} dengan nilai {project_values}")
            cursor.execute(update_project_query, project_values)
            print("DEBUG: Proyek utama berhasil diupdate.")

            # 2. Update anggota tim: Hapus yang lama, masukkan yang baru
            print("DEBUG: Menghapus anggota tim lama.")
            cursor.execute("DELETE FROM project_members WHERE project_id = %s", (project_id,))

            if selected_members_ids:
                member_values = []
                for employee_id in selected_members_ids:
                    member_values.append((project_id, employee_id, 'Anggota Proyek'))

                insert_members_query = "INSERT INTO project_members (project_id, employee_id, role_in_project) VALUES (%s, %s, %s)"
                print(f"DEBUG: Menjalankan kueri insert anggota tim baru: {insert_members_query} dengan nilai {member_values}")
                cursor.executemany(insert_members_query, member_values)
                print("DEBUG: Anggota tim baru berhasil dimasukkan.")
            else:
                print("DEBUG: Tidak ada anggota tim yang dipilih untuk proyek ini.")

            conn.commit()
            print("DEBUG: Transaksi database berhasil di-commit. Mengalihkan...")
            flash('Proyek berhasil diperbarui!', 'success')
            return redirect(url_for('proyek'))

        else: # request.method == 'GET'
            cursor.execute("""
                SELECT id, project_name, description, start_date, end_date, status, progress_percentage,
                       client_company, project_leader_id, budget, total_expenses, estimated_duration_days
                FROM projects WHERE id = %s
            """, (project_id,))
            project = cursor.fetchone()

            if not project:
                flash('Proyek tidak ditemukan.', 'danger')
                return redirect(url_for('proyek'))

            project['start_date_formatted'] = project['start_date'].strftime('%Y-%m-%d') if project['start_date'] else ''
            project['end_date_formatted'] = project['end_date'].strftime('%Y-%m-%d') if project['end_date'] else ''

            cursor.execute("""
                SELECT e.id AS employee_id, e.name AS employee_name
                FROM project_members pm
                JOIN employees e ON pm.project_id = %s AND pm.employee_id = e.id
                ORDER BY e.name ASC
            """, (project_id,))
            project_current_members = cursor.fetchall()
            selected_members_ids = [m['employee_id'] for m in project_current_members]
            print(f"DEBUG: Data proyek untuk edit: {project}")
            print(f"DEBUG: Anggota tim yang sudah dipilih: {selected_members_ids}")

    except Error as e:
        if conn and conn.is_connected() and conn.in_transaction:
            conn.rollback()
            print("DEBUG: Transaksi di-rollback karena error.")
        print(f"ERROR proyek_edit: Terjadi kesalahan database: {e}")
        flash(f"Gagal memuat atau memperbarui proyek: {e}", "danger")
        return redirect(url_for('proyek_detail', project_id=project_id if project_id else ''))

    finally:
        if conn and conn.is_connected():
            print("DEBUG: Menutup koneksi database.")
            conn.close()

    return render_template(f'{current_user_role}/proyek_edit.html',
                           user=current_user_data,
                           current_user_display_name=current_user_display_name,
                           current_user_display_jabatan=current_user_display_jabatan,
                           project=project,
                           all_employees=all_employees,
                           selected_members_ids=selected_members_ids,
                           css_version=css_version,
                           now=datetime.now())

@app.route('/proyek/delete/<project_id>', methods=['POST'])
@login_required
def proyek_delete(project_id):
    conn = get_mysql_connection()
    if conn:
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM projects WHERE id = %s", (project_id,))
            conn.commit()
            flash('Proyek berhasil dihapus!', 'success')
        except Error as e:
            print(f"ERROR delete_proyek: Gagal menghapus proyek: {e}")
            flash(f"Gagal menghapus proyek: {e}", "danger")
        finally:
            if conn:
                conn.close()
    return redirect(url_for('proyek')) # Redirect kembali ke daftar proyek


if __name__ == '__main__':
    app.run(debug=True, port=8000)
