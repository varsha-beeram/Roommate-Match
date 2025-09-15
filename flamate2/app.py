from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
from werkzeug.utils import secure_filename
import os, json, csv
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'flatmate_secret'
UPLOAD_FOLDER = 'static/uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
USER_DB = 'users.json'
LOGIN_LOG = 'login_logs.csv'

# ✅ Global variable to store messages in memory
all_messages = {}

if not os.path.exists(USER_DB):
    with open(USER_DB, 'w') as f:
        json.dump({}, f)

if not os.path.exists(LOGIN_LOG):
    with open(LOGIN_LOG, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Username', 'Login Time'])

def load_users():
    with open(USER_DB, 'r') as f:
        return json.load(f)

def save_users(users):
    with open(USER_DB, 'w') as f:
        json.dump(users, f)

def log_login(username):
    with open(LOGIN_LOG, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([username, datetime.now().strftime('%Y-%m-%d %H:%M:%S')])

@app.route('/')
def home():
    return render_template('home.html')

from werkzeug.utils import secure_filename

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        data = request.form
        files = request.files

        username = data['username']
        password = data['password']
        confirm_password = data['confirm_password']

        if password != confirm_password:
            return 'Passwords do not match!'

        users = load_users()
        if username in users:
            return 'Username already exists!'

        # Handle Profile Photo (Required)
        if 'profile_photo' not in files or files['profile_photo'].filename == '':
            return "Profile photo is required!", 400

        profile_photo = files['profile_photo']
        profile_filename = secure_filename(profile_photo.filename)
        profile_photo.save(os.path.join(app.config['UPLOAD_FOLDER'], profile_filename))

        # Handle Cover Photo (Required)
        if 'cover_photo' not in files or files['cover_photo'].filename == '':
            return "Cover photo is required!", 400

        cover_photo = files['cover_photo']
        cover_filename = secure_filename(cover_photo.filename)
        cover_photo.save(os.path.join(app.config['UPLOAD_FOLDER'], cover_filename))

        # Handle Flat Photos (Optional)
        flat_photos = request.files.getlist('flat_photos')
        flat_filenames = []

        for photo in flat_photos:
            if photo and photo.filename != '':
                fname = secure_filename(photo.filename)
                photo.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
                flat_filenames.append(fname)

        users[username] = {
            'password': password,
            'profile_photo': profile_filename,
            'cover_photo': cover_filename,
            'flat_photos': flat_filenames,
            'location': data['location'],
            'name': data['name'],
            'friends': [],
            'requests': [],
            'messages': []
        }
        save_users(users)
        return redirect('/login')

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        users = load_users()

        if username in users and users[username]['password'] == password:
            session['user'] = username
            log_login(username)
            return redirect('/dashboard')
        else:
            return 'Invalid credentials!'
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/login')
    users = load_users()
    current_user = session['user']
    user_data = users[current_user]

    # Prepare last message and time per friend
    last_messages = {}
    last_times = {}

    for friend in user_data['friends']:
        key = tuple(sorted([current_user, friend]))
        msg_list = all_messages.get(key, [])
        if msg_list:
            last_messages[friend] = msg_list[-1]['text']
            last_times[friend] = msg_list[-1]['time']
        else:
            last_messages[friend] = "No messages yet..."
            last_times[friend] = ""

    return render_template('dashboard.html', user=current_user, data=user_data, users=users,
                           last_messages=last_messages, last_times=last_times)

# Classic GET-based friend request route (redirects to dashboard)
@app.route('/send_request/<path:to_user>')
def send_request_get(to_user):
    if 'user' not in session:
        return redirect('/login')

    users = load_users()
    current_user = session['user']

    if to_user not in users:
        return 'User not found!', 404

    if current_user not in users[to_user].get('requests', []):
        users[to_user].setdefault('requests', []).append(current_user)
        save_users(users)

    return redirect('/dashboard')


# POST-based AJAX friend request route (used for swipe right)
@app.route('/send_request_ajax/<path:username>', methods=['POST'])
def send_request_ajax(username):
    if 'user' not in session:
        return redirect('/login')

    users = load_users()
    current_user = session['user']

    if username not in users:
        return 'User not found!', 404

    target_user = users[username]

    if current_user not in target_user.get('requests', []) and current_user not in target_user.get('friends', []):
        target_user.setdefault('requests', []).append(current_user)
        save_users(users)

    return jsonify({'status': 'request_sent'})



@app.route('/accept_request/<from_user>')
def accept_request(from_user):
    users = load_users()
    current_user = session['user']
    if from_user in users[current_user]['requests']:
        users[current_user]['requests'].remove(from_user)
        users[current_user]['friends'].append(from_user)
        users[from_user]['friends'].append(current_user)
        save_users(users)
    return redirect('/dashboard')

@app.route('/get_messages')
def get_messages():
    if 'user' not in session:
        return jsonify([])

    current_user = session['user']
    to_user = request.args.get('to_user')
    if not to_user:
        return jsonify([])

    key = tuple(sorted([current_user, to_user]))
    messages = all_messages.get(key, [])
    return jsonify(messages)

@app.route('/send_message', methods=['POST'])
def send_message():
    if 'user' not in session:
        return 'Unauthorized', 401

    from_user = session['user']
    to_user = request.form.get('to_user')
    message = request.form.get('message')

    if not to_user or not message:
        return 'Bad Request', 400

    key = tuple(sorted([from_user, to_user]))
    if key not in all_messages:
        all_messages[key] = []

    all_messages[key].append({
        'from': from_user,
        'to': to_user,
        'text': message,
        'time': datetime.now().strftime('%I:%M %p')
    })

    return 'OK'

@app.route('/purpose', methods=['GET', 'POST'])
def purpose():
    user_type = request.args.get('type')  # This will be 'have_flat' or 'find_flat'
    
    if request.method == 'POST':
        purpose = request.form.get('purpose')
        if not purpose:
            return render_template('purpose.html', error="Please select a purpose.")
        session['purpose'] = purpose
        return redirect(url_for('gender_preferences'))  # Change destination as needed
    
    return render_template('purpose.html', user_type=user_type)

@app.route('/gender-preferences', methods=['GET', 'POST'])
def gender_preferences():
    if request.method == 'POST':
        genders = request.form.getlist('gender')
        if not genders:
            return render_template('gender_preferences.html', error="Please select at least one option.")
        session['genders'] = genders
        return redirect(url_for('budget'))
    return render_template('gender_preferences.html')

@app.route('/budget', methods=['GET', 'POST'])
def budget():
    if request.method == 'POST':
        budget_range = request.form.get('budget')
        negotiation = request.form.get('negotiation')

        if not budget_range or not negotiation:
            return render_template('budget.html', error="Please select both budget and negotiation option.")

        session['budget'] = budget_range
        session['negotiation'] = negotiation

        return redirect(url_for('location_preferences'))

    return render_template('budget.html')

@app.route('/location-preferences', methods=['GET', 'POST'])
def location_preferences():
    if request.method == 'POST':
        city = request.form.get('city')
        areas_raw = request.form.get('areas')

        if not city or not areas_raw:
            return render_template('location_preferences.html', error="Please select city and at least one area.")

        areas = [a.strip() for a in areas_raw.split(',') if a.strip()]
        session['city'] = city
        session['areas'] = areas

        return redirect(url_for('lifestyle'))

    return render_template('location_preferences.html')

@app.route('/lifestyle', methods=['GET', 'POST'])
def lifestyle():
    if request.method == 'POST':
        age = request.form.get('age')
        sleep = request.form.get('sleep')
        smoke = request.form.get('smoke')
        roommate_smoke = request.form.get('roommate_smoke')
        drink = request.form.get('drink')
        roommate_drink = request.form.get('roommate_drink')
        cook = request.form.get('cook')
        food_pref = request.form.get('food_pref')
        roommate_food = request.form.get('roommate_food')

        if not all([age, sleep, smoke, roommate_smoke, drink, roommate_drink, cook, food_pref, roommate_food]):
            return render_template('lifestyle.html', error="Please complete all fields.")

        session['age'] = age
        session['sleep'] = sleep
        session['smoke'] = smoke
        session['roommate_smoke'] = roommate_smoke
        session['drink'] = drink
        session['roommate_drink'] = roommate_drink
        session['cook'] = cook
        session['food_pref'] = food_pref
        session['roommate_food'] = roommate_food

        return redirect(url_for('cleanliness'))
    return render_template('lifestyle.html')

@app.route('/cleanliness', methods=['GET', 'POST'])
def cleanliness():
    if request.method == 'POST':
        tidiness = request.form.get('tidiness')
        cleaning_frequency = request.form.get('cleaning_frequency')
        cleanliness_rules = request.form.get('cleanliness_rules')
        shared_space_importance = request.form.get('shared_space_importance')

        if not all([tidiness, cleaning_frequency, cleanliness_rules, shared_space_importance]):
            return render_template('cleanliness.html', error="Please complete all fields.")

        session['tidiness'] = tidiness
        session['cleaning_frequency'] = cleaning_frequency
        session['cleanliness_rules'] = cleanliness_rules
        session['shared_space_importance'] = shared_space_importance

        return redirect(url_for('social_preferences'))
    return render_template('cleanliness.html')

@app.route('/social', methods=['GET', 'POST'])
def social_preferences():
    if request.method == 'POST':
        social_level = request.form.get('social_level')
        guests = request.form.get('guests')
        parties = request.form.get('parties')
        bonding = request.form.get('bonding')

        if not all([social_level, guests, parties, bonding]):
            return render_template('social.html', error="Please complete all fields.")

        session['social_level'] = social_level
        session['guests'] = guests
        session['parties'] = parties
        session['bonding'] = bonding

        return redirect(url_for('work_routine'))

    return render_template('social.html')

@app.route('/work-routine', methods=['GET', 'POST'])
def work_routine():
    if request.method == 'POST':
        profession = request.form.get('profession')
        profession_detail = request.form.get('profession_detail')
        schedule = request.form.get('schedule')
        quiet_env = request.form.get('quiet_env')

        if not all([profession, schedule, quiet_env]):
            return render_template('work_routine.html', error="Please complete all required fields.")

        session['profession'] = profession
        session['profession_detail'] = profession_detail or ""
        session['schedule'] = schedule
        session['quiet_env'] = quiet_env

        return redirect(url_for('pets'))

    return render_template('work_routine.html')

@app.route('/pets', methods=['GET', 'POST'])
def pets():
    if request.method == 'POST':
        has_pets = request.form.get('has_pets')
        okay_with_pets = request.form.get('okay_with_pets')
        additional_info = request.form.get('additional_info', '').strip()

        if not has_pets or not okay_with_pets:
            return render_template('pets.html', error="Please answer all required questions.", user=session['user'])

        session['has_pets'] = has_pets
        session['okay_with_pets'] = okay_with_pets
        session['additional_info'] = additional_info
        users = load_users()
        current_user = session['user']

        if current_user in users:
            users[current_user]['purpose'] = session.get('purpose')
            users[current_user]['genders'] = session.get('genders')
            users[current_user]['budget'] = session.get('budget')
            users[current_user]['negotiation'] = session.get('negotiation')
            users[current_user]['city'] = session.get('city')
            users[current_user]['areas'] = session.get('areas')

            users[current_user]['age'] = session.get('age')
            users[current_user]['sleep'] = session.get('sleep')
            users[current_user]['smoke'] = session.get('smoke')
            users[current_user]['roommate_smoke'] = session.get('roommate_smoke')
            users[current_user]['drink'] = session.get('drink')
            users[current_user]['roommate_drink'] = session.get('roommate_drink')
            users[current_user]['cook'] = session.get('cook')
            users[current_user]['food_pref'] = session.get('food_pref')
            users[current_user]['roommate_food'] = session.get('roommate_food')

            users[current_user]['tidiness'] = session.get('tidiness')
            users[current_user]['cleaning_frequency'] = session.get('cleaning_frequency')
            users[current_user]['cleanliness_rules'] = session.get('cleanliness_rules')
            users[current_user]['shared_space_importance'] = session.get('shared_space_importance')

            users[current_user]['social_level'] = session.get('social_level')
            users[current_user]['guests'] = session.get('guests')
            users[current_user]['parties'] = session.get('parties')
            users[current_user]['bonding'] = session.get('bonding')

            users[current_user]['profession'] = session.get('profession')
            users[current_user]['profession_detail'] = session.get('profession_detail')
            users[current_user]['schedule'] = session.get('schedule')
            users[current_user]['quiet_env'] = session.get('quiet_env')

            users[current_user]['has_pets'] = session.get('has_pets')
            users[current_user]['okay_with_pets'] = session.get('okay_with_pets')
            users[current_user]['additional_info'] = session.get('additional_info')

            save_users(users)

        flash("Setup completed! You're ready to explore matches.")
        return redirect(url_for('profile', username=session['user']))

    return render_template('pets.html', user=session['user'])

@app.route('/profile/<username>')
def profile(username):
    if 'user' not in session:
        return redirect('/login')

    users = load_users()

    if username not in users:
        return 'User not found!', 404

    current_user = session['user']
    user_data = users[username]
    is_friend = current_user in user_data.get('friends', [])
    has_sent_request = current_user in user_data.get('requests', [])

    return render_template('profile.html', user_data=user_data, username=username,
                           is_friend=is_friend, has_sent_request=has_sent_request,
                           current_user=current_user, users=users)

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True)
