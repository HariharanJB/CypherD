from flask import Flask, jsonify, render_template, request, redirect, url_for, session
from mnemonic import Mnemonic
import requests
from web3 import EthereumTesterProvider, Web3, HTTPProvider
from web3.auto import w3
from eth_account import Account

from Crypto.Cipher import AES
from Crypto.Protocol.KDF import PBKDF2
from Crypto.Random import get_random_bytes
import base64
import os
import time
from bson import ObjectId

from pymongo.mongo_client import MongoClient
from pymongo.server_api import ServerApi
import pymongo
import bcrypt
import random

from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = 'your_secret_key'
uri = "mongodb+srv://Cluster40023:3miLNJ37LKDXxy23@cluster40023.a9iv4c8.mongodb.net/?retryWrites=true&w=majority&appName=Cluster40023"
# Create a new client and connect to the server
client = MongoClient(uri, server_api=ServerApi('1'))

try:
    client.admin.command('ping')
    print("Pinged your deployment. You successfully connected to MongoDB!")
except Exception as e:
    print(e)


db = client["wallet1"]
users = db.users
accounts = db.accounts
transactions = db.transactions

INFURA_ID = "30f4e4becc5f412d8d3903968b817f02"

Account.enable_unaudited_hdwallet_features()

def get_eth_price_usd(coin):
    """Get ETH price in USD using Skip API"""
    try:
        
        url = "https://api.skip.build/v2/fungible/msgs_direct"
        payload = {
            "source_asset_denom": "ethereum-native",
            "source_asset_chain_id": "1",
            "dest_asset_denom": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",  # USDC
            "dest_asset_chain_id": "1",
            "amount_in": "1000000000000000000",  # 1 ETH in wei
            "chain_ids_to_addresses": {
                "1": "0x742d35Cc6634C0532925a3b8D4C9db96c728b0B4"
            },
            "slippage_tolerance_percent": "1",
            "smart_swap_options": {
                "evm_swaps": True
            },
            "allow_unsafe": False
        }
        
        print(f"Skip API price request: {payload}")
        response = requests.post(url, json=payload)
        print(f"Skip API price response status: {response.status_code}")
        print(f"Skip API price response: {response.text}")
        
        if response.status_code == 200:
            data = response.json()
            
            try:
                def find_amount_in_dict(d, target_key='amount'):
                    if isinstance(d, dict):
                        for key, value in d.items():
                            if key == target_key and isinstance(value, (str, int, float)):
                                return value
                            elif isinstance(value, (dict, list)):
                                result = find_amount_in_dict(value, target_key)
                                if result is not None:
                                    return result
                    elif isinstance(d, list):
                        for item in d:
                            result = find_amount_in_dict(item, target_key)
                            if result is not None:
                                return result
                    return None
                
                amount_found = find_amount_in_dict(data)
                if amount_found:
                    usd_amount = float(amount_found) / 1e6
                    print(f"Extracted ETH price from Skip API: ${usd_amount}")
                    return usd_amount
                
                print("Could not parse ETH price from Skip API response")
                
            except Exception as parse_error:
                print(f"Error parsing Skip API price response: {parse_error}")
            
            print("Using default ETH price: $2000")
            return 2000.0
            
        else:
            print(f"Skip API price error: {response.status_code} - {response.text}")
            print("Using default ETH price: $2000")
            return 2000.0
            
    except Exception as e:
        print(f"Error getting ETH price: {e}")
        print("Using default ETH price: $2000")
        return 2000.0

def get_eth_amount_from_usd(usd_amount):
    """Get ETH amount equivalent to USD using Skip API"""
    try:
        url = "https://api.skip.build/v2/fungible/msgs_direct"
        payload = {
            "source_asset_denom": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
            "source_asset_chain_id": "1",
            "dest_asset_denom": "ethereum-native",
            "dest_asset_chain_id": "1",
            "amount_in": str(int(float(usd_amount) * 1000000)),  
            "chain_ids_to_addresses": {
                "1": "0x742d35Cc6634C0532925a3b8D4C9db96c728b0B4"
            },
            "slippage_tolerance_percent": "1",
            "smart_swap_options": {
                "evm_swaps": True
            },
            "allow_unsafe": False
        }
        
        print(f"Skip API request: {payload}")
        response = requests.post(url, json=payload)
        print(f"Skip API response status: {response.status_code}")
        print(f"Skip API response: {response.text}")
        
        if response.status_code == 200:
            data = response.json()
            
            try:
                if 'msgs' in data and len(data['msgs']) > 0:
                    msg = data['msgs'][0]
                    
                    if 'msg' in msg:
                        msg_data = msg['msg']
                        if 'amount' in msg_data:
                            amount_data = msg_data['amount']
                            if isinstance(amount_data, list) and len(amount_data) > 0:
                                amount_str = amount_data[0].get('amount', '0')
                                eth_amount = float(amount_str) / 1e18
                                print(f"Extracted ETH amount from Skip API: {eth_amount}")
                                return eth_amount
                    
                    if 'value' in msg:
                        value_data = msg['value']
                        if 'amount' in value_data:
                            amount_str = value_data['amount']
                            eth_amount = float(amount_str) / 1e18
                            print(f"Extracted ETH amount from Skip API (alt): {eth_amount}")
                            return eth_amount
                
                if 'route' in data:
                    route = data['route']
                    if 'estimated_amount_out' in route:
                        amount_str = route['estimated_amount_out']
                        eth_amount = float(amount_str) / 1e18
                        print(f"Extracted ETH amount from route: {eth_amount}")
                        return eth_amount
                
                def find_amount_in_dict(d, target_key='amount'):
                    if isinstance(d, dict):
                        for key, value in d.items():
                            if key == target_key and isinstance(value, (str, int, float)):
                                return value
                            elif isinstance(value, (dict, list)):
                                result = find_amount_in_dict(value, target_key)
                                if result is not None:
                                    return result
                    elif isinstance(d, list):
                        for item in d:
                            result = find_amount_in_dict(item, target_key)
                            if result is not None:
                                return result
                    return None
                
                amount_found = find_amount_in_dict(data)
                if amount_found:
                    eth_amount = float(amount_found) / 1e18
                    print(f"Found ETH amount in response: {eth_amount}")
                    return eth_amount
                
                print("Could not parse ETH amount from Skip API response, using fallback")
                
            except Exception as parse_error:
                print(f"Error parsing Skip API response: {parse_error}")
            
            eth_price = get_eth_price_usd("ethereum")
            fallback_amount = float(usd_amount) / eth_price
            print(f"Using fallback conversion: {fallback_amount} ETH")
            return fallback_amount
            
        else:
            print(f"Skip API error: {response.status_code} - {response.text}")
            eth_price = get_eth_price_usd("ethereum")
            fallback_amount = float(usd_amount) / eth_price
            print(f"Using fallback conversion: {fallback_amount} ETH")
            return fallback_amount
            
    except Exception as e:
        print(f"Error getting ETH amount from USD: {e}")
        eth_price = get_eth_price_usd("ethereum")
        fallback_amount = float(usd_amount) / eth_price
        print(f"Using fallback conversion: {fallback_amount} ETH")
        return fallback_amount


def get_wallet_balance(address, user_id=None):
    if user_id:
        account_data = accounts.find_one({"user_id": ObjectId(user_id), "address": address})
        if account_data:
            return float(account_data.get('mock_balance', 0))
    return 0.0



@app.route('/')
def index():
    return render_template('index.html')

@app.route('/new_account', methods=['GET'])
def new_account():
    mnemo = Mnemonic("english")
    mnemonic = mnemo.generate(strength=128)
    session['mnemonic'] = mnemonic

    return render_template('new_account.html', mnemonic=mnemonic)

@app.route('/existing_account', methods=['GET', 'POST'])
def existing_account():
    random_numbers = random.sample(range(1, 13), 12)
    session['random_numbers'] = random_numbers
    return render_template('existing_account.html', random_numbers=random_numbers)

@app.route('/set_password', methods=['GET'])
def set_password():
    random_numbers = random.sample(range(1, 13), 5)
    session['random_numbers'] = random_numbers
    return render_template('set_password.html', random_numbers=random_numbers)

@app.route('/verify_new_mnemonic', methods=['POST'])
def verify_new_mnemonic():
    random_numbers = session.get('random_numbers', [])
    print("random_numbers:", random_numbers)

    mnemonic = session.get("mnemonic")
    mnemonics = mnemonic.split(" ")

    flag_count = 0
    for i in random_numbers:
        if request.form.get(f"mnemonic{str(i)}")!= None:
            if request.form.get(f"mnemonic{str(i)}") == mnemonics[i-1]:
                flag_count += 1
    
    if flag_count == 5:
        password = request.form['password']
        email = request.form['email']

        salt = get_random_bytes(16) 
        key = PBKDF2(password, salt, dkLen=32)  

        cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")
        ciphertext, tag = cipher.encrypt_and_digest(mnemonic.encode('utf-8'))

        encrypted_mnemonic = base64.b64encode(ciphertext).decode('utf-8')
        encrypted_salt = base64.b64encode(salt).decode('utf-8')
        encrypted_tag = base64.b64encode(tag).decode('utf-8')

        user_id = users.insert_one({
            "password": password,
            "email": email,
            "encrypted_mnemonic": encrypted_mnemonic,
            "salt": encrypted_salt,
            "tag": encrypted_tag
        }).inserted_id
        print("User ID:", user_id)

        account = Account.from_mnemonic(mnemonic, account_path=f"m/44'/60'/0'/0/0")
        print("Account Address:", account.address)
        print("Private Key:", account._private_key.hex())

        salt = get_random_bytes(16)  
        key = PBKDF2(encrypted_mnemonic, salt, dkLen=32) 

        private_key = account._private_key.hex()  
        cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")  
        ciphertext, tag = cipher.encrypt_and_digest(bytes(private_key, 'utf-8'))

        encrypted_private_key = base64.b64encode(ciphertext).decode('utf-8')
        encrypted_salt = base64.b64encode(salt).decode('utf-8')
        encrypted_tag = base64.b64encode(tag).decode('utf-8')

        mock_balance = round(random.uniform(1.0, 10.0), 4)
        
        account_id = accounts.insert_one({
            "user_id": ObjectId(str(user_id)),
            "address": account.address,
            "encrypted_private_key": encrypted_private_key,
            "salt": encrypted_salt,
            "tag": encrypted_tag,
            "mock_balance": mock_balance
        }).inserted_id

        session['user_id'] = str(user_id)
        session['password'] = str(password)

        return redirect(url_for('dashboard'))
    else:
        return redirect(url_for('set_password'), msg="Invalid Mnemonic")



@app.route('/verify_existing_mnemonic', methods=['POST'])
def verify_existing_mnemonic():
    random_numbers = session.get('random_numbers', [])
    print("random_numbers:", random_numbers)

    mnemonics = []

    for i in range(1, 13):
        if request.form.get(f"mnemonic{str(i)}")!= None:
            mnemonics.append(request.form.get(f"mnemonic{str(i)}"))
    
    if len(mnemonics) == 12:
        password = request.form['password']
        email = request.form['email']
        mnemonic = " ".join(mnemonics)

        salt = get_random_bytes(16)  
        key = PBKDF2(password, salt, dkLen=32)  

        cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")
        ciphertext, tag = cipher.encrypt_and_digest(mnemonic.encode('utf-8'))

        encrypted_mnemonic = base64.b64encode(ciphertext).decode('utf-8')
        encrypted_salt = base64.b64encode(salt).decode('utf-8')
        encrypted_tag = base64.b64encode(tag).decode('utf-8')

        user_id = users.insert_one({
            "password": password,
            "email": email,
            "encrypted_mnemonic": encrypted_mnemonic,
            "salt": encrypted_salt,
            "tag": encrypted_tag
        }).inserted_id
        print("User ID:", user_id)

        account = Account.from_mnemonic(mnemonic, account_path=f"m/44'/60'/0'/0/0")
        print("Account Address:", account.address)
        print("Private Key:", account._private_key.hex())

        salt = get_random_bytes(16)  
        key = PBKDF2(encrypted_mnemonic, salt, dkLen=32) 

        private_key = account._private_key.hex()  
        cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")  
        ciphertext, tag = cipher.encrypt_and_digest(bytes(private_key, 'utf-8'))

        encrypted_private_key = base64.b64encode(ciphertext).decode('utf-8')
        encrypted_salt = base64.b64encode(salt).decode('utf-8')
        encrypted_tag = base64.b64encode(tag).decode('utf-8')

        mock_balance = round(random.uniform(1.0, 10.0), 4)
        
        account_id = accounts.insert_one({
            "user_id": ObjectId(str(user_id)),
            "address": account.address,
            "encrypted_private_key": encrypted_private_key,
            "salt": encrypted_salt,
            "tag": encrypted_tag,
            "mock_balance": mock_balance
        }).inserted_id

        session['user_id'] = str(user_id)
        session['password'] = str(password)

        return redirect(url_for('dashboard'))
    else:
        return redirect(url_for('set_password'), msg="Invalid Mnemonic")


@app.route('/api/add_new_account', methods=['POST'])
def add_new_account():
    
    user_id = request.json.get("user_id")

    user_data = users.find_one({"_id": ObjectId(user_id)})
    if user_data is None:
        return jsonify({"status": "error", "message": "User does not exist"})
    
    total_account = accounts.count_documents({"user_id": ObjectId(user_id)})
    print("total_account", total_account)
    if total_account >= 10:
        return jsonify({"status": "error", "message": "You have reached the maximum number of accounts"})
    
    print(user_data['encrypted_mnemonic'])
    encrypted_mnemonic = user_data['encrypted_mnemonic']
    encrypted_salt = user_data['salt']
    encrypted_tag = user_data['tag']
    password = user_data['password']

    
    ciphertext = base64.b64decode(encrypted_mnemonic)
    salt = base64.b64decode(encrypted_salt)
    tag = base64.b64decode(encrypted_tag)

    print(salt, tag, ciphertext)

    key = PBKDF2(password, salt, dkLen=32)

    cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")
    decrypted_mnemonic_bytes = cipher.decrypt_and_verify(ciphertext, tag)

    decrypted_mnemonic = decrypted_mnemonic_bytes.decode('utf-8')
    print("Decrypted Mnemonic:", decrypted_mnemonic)
    account = Account.from_mnemonic(decrypted_mnemonic, account_path=f"m/44'/60'/0'/0/{total_account}")
    print("Account Address:", account.address)
    print("Private Key:", account._private_key.hex())

    salt = get_random_bytes(16)  
    key = PBKDF2(encrypted_mnemonic, salt, dkLen=32)  

    private_key = account._private_key.hex() 
    cipher = AES.new(key, AES.MODE_EAX, nonce=b"1")  
    ciphertext, tag = cipher.encrypt_and_digest(bytes(private_key, 'utf-8'))

    encrypted_private_key = base64.b64encode(ciphertext).decode('utf-8')
    encrypted_salt = base64.b64encode(salt).decode('utf-8')
    encrypted_tag = base64.b64encode(tag).decode('utf-8')

    account_id = accounts.insert_one({
        "user_id": ObjectId(user_id),
        "address": account.address,
        "encrypted_private_key": encrypted_private_key,
        "salt": encrypted_salt,
        "tag": encrypted_tag
    }).inserted_id

    return jsonify({"status": "success", "message": "New account added successfully", "address": account.address})



@app.route('/api/prepare_transfer', methods=['POST'])
def prepare_transfer():
    """Prepare transfer message for user to sign"""
    sAddress = request.json.get("sAddress")
    rAddress = request.json.get("rAddress")
    amount = request.json.get("amount")
    amount_type = request.json.get("amount_type", "ETH")  
    user_id = request.json.get("user_id")
    
    account_data = accounts.find_one({"user_id": ObjectId(user_id), "address": sAddress})
    if account_data is None:
        return jsonify({"status": "error", "message": "Account does not exist"})
    
    current_balance = account_data.get('mock_balance', 0)
    
    if amount_type == "USD":
        eth_amount = get_eth_amount_from_usd(amount)
        if eth_amount > current_balance:
            return jsonify({"status": "error", "message": "Insufficient balance"})
        message = f"Transfer {eth_amount:.6f} ETH (${amount} USD) to {rAddress} from {sAddress}"
    else:
        eth_amount = float(amount)
        if eth_amount > current_balance:
            return jsonify({"status": "error", "message": "Insufficient balance"})
        message = f"Transfer {eth_amount} ETH to {rAddress} from {sAddress}"
    
    session['pending_transfer'] = {
        'sAddress': sAddress,
        'rAddress': rAddress,
        'amount': eth_amount,
        'amount_type': amount_type,
        'original_amount': amount,
        'user_id': user_id,
        'timestamp': int(time.time())
    }
    
    return jsonify({
        "status": "success", 
        "message": message,
        "eth_amount": eth_amount
    })

@app.route('/api/execute_transfer_direct', methods=['POST'])
def execute_transfer_direct():
    """Execute transfer directly without signing modal (concurrent processing)"""
    sAddress = request.json.get("sAddress")
    rAddress = request.json.get("rAddress")
    amount = request.json.get("amount")
    amount_type = request.json.get("amount_type", "ETH")
    user_id = request.json.get("user_id")
    signature = request.json.get("signature")
    
    if not signature:
        return jsonify({"status": "error", "message": "Invalid signature"})
    
    sender_account = accounts.find_one({"user_id": ObjectId(user_id), "address": sAddress})
    if not sender_account:
        return jsonify({"status": "error", "message": "Sender account not found"})
    
    if amount_type == "USD":
        eth_amount = get_eth_amount_from_usd(amount)
        original_amount = amount
    else:
        eth_amount = float(amount)
        original_amount = amount
    
    current_balance = sender_account.get('mock_balance', 0)
    if eth_amount > current_balance:
        return jsonify({"status": "error", "message": "Insufficient balance"})
    
    recipient_account = accounts.find_one({"address": rAddress})
    if not recipient_account:
        accounts.insert_one({
            "address": rAddress,
            "mock_balance": 0.0,
            "is_ghost_account": True
        })
        recipient_balance = 0.0
    else:
        recipient_balance = recipient_account.get('mock_balance', 0.0)
    
    new_sender_balance = current_balance - eth_amount
    new_recipient_balance = recipient_balance + eth_amount
    
    accounts.update_one(
        {"user_id": ObjectId(user_id), "address": sAddress},
        {"$set": {"mock_balance": new_sender_balance}}
    )
    
    accounts.update_one(
        {"address": rAddress},
        {"$set": {"mock_balance": new_recipient_balance}}
    )
    
    transaction_id = transactions.insert_one({
        "from_address": sAddress,
        "to_address": rAddress,
        "amount": eth_amount,
        "amount_type": amount_type,
        "original_amount": original_amount,
        "timestamp": int(time.time()),
        "status": "completed"
    }).inserted_id
    
    send_notification(sAddress, eth_amount, "sent")
    send_notification(rAddress, eth_amount, "received")
    
    return jsonify({
        "status": "success", 
        "message": "Transfer completed successfully",
        "transaction_id": str(transaction_id)
    })

def send_notification(address, amount, action, recipient_email="hariharanjb03@gmail.com"):
    """Send notification to user via email"""
    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        
        smtp_server = "smtp.gmail.com"
        smtp_port = 587
        sender_email = os.getenv("GMAIL_USER", "email@gmail.com")
        sender_password = os.getenv("GMAIL_PASSWORD", "password")
        
        if not recipient_email:
            user_account = accounts.find_one({"address": address})
            if user_account and user_account.get('user_id'):
                user_data = users.find_one({"_id": user_account['user_id']})
                if user_data and user_data.get('email'):
                    recipient_email = user_data['email']
                else:
                    recipient_email = "hariharanjb03@gmail.com"
            else:
                recipient_email = "hariharanjb03@gmail.com"
        
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = f"🔔 CypherD Wallet - Transaction {action.title()}"
        
        html_body = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: 'Inter', Arial, sans-serif; line-height: 1.6; color: #333; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                .content {{ background: #f8fafc; padding: 30px; border-radius: 0 0 10px 10px; }}
                .transaction-details {{ background: white; padding: 20px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #6366f1; }}
                .amount {{ font-size: 24px; font-weight: bold; color: #6366f1; }}
                .address {{ font-family: monospace; background: #e2e8f0; padding: 8px; border-radius: 4px; word-break: break-all; }}
                .footer {{ text-align: center; margin-top: 30px; color: #64748b; font-size: 14px; }}
                .button {{ display: inline-block; background: #6366f1; color: white; padding: 12px 24px; text-decoration: none; border-radius: 8px; margin: 10px 0; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🔔 CypherD Wallet</h1>
                    <p>Transaction Notification</p>
                </div>
                <div class="content">
                    <h2>Transaction {action.title()} Successfully!</h2>
                    <div class="transaction-details">
                        <p><strong>Action:</strong> {action.title()}</p>
                        <p><strong>Amount:</strong> <span class="amount">{amount} ETH</span></p>
                        <p><strong>Address:</strong> <span class="address">{address}</span></p>
                        <p><strong>Time:</strong> {time.strftime('%Y-%m-%d %H:%M:%S UTC')}</p>
                        <p><strong>Status:</strong> ✅ Completed</p>
                    </div>
                    <p>Your transaction has been processed successfully. You can view your transaction history in your wallet dashboard.</p>
                    <div style="text-align: center;">
                        <a href="http://localhost:5002/dashboard" class="button">View Dashboard</a>
                    </div>
                </div>
                <div class="footer">
                    <p>This is an automated message from CypherD Wallet.</p>
                    <p>If you didn't make this transaction, please contact support immediately.</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(html_body, 'html'))
        
        if sender_email == "your-email@gmail.com" or sender_password == "your-app-password":
            print(f"Email credentials not configured. Skipping email notification.")
            print(f"Console Notification: {address} {action} {amount} ETH")
            return
        
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()
        server.login(sender_email, sender_password)
        text = msg.as_string()
        server.sendmail(sender_email, recipient_email, text)
        server.quit()
        
        print(f"Email notification sent to {recipient_email}: {address} {action} {amount} ETH")
        
    except smtplib.SMTPAuthenticationError as e:
        print(f"SMTP Authentication failed: {e}")
        print(f"Console Notification: {address} {action} {amount} ETH")
    except Exception as e:
        print(f"Failed to send email notification: {e}")
        print(f"Console Notification: {address} {action} {amount} ETH")

@app.route('/api/get_balance', methods=['GET'])
def get_balance():
    """Get balance for a specific address"""
    user_id = request.args.get("user_id")
    address = request.args.get("address")
    
    balance = get_wallet_balance(address, user_id)
    
    eth_price = float(get_eth_price_usd("ethereum"))
    usd_value = balance * eth_price
    
    return jsonify({
        "status": "success",
        "balance": balance,
        "usd": "{:.2f}".format(usd_value)
    })


@app.route('/api/simulate_receive', methods=['POST'])
def simulate_receive():
    """Simulate receiving funds to an address"""
    address = request.json.get("address")
    amount = request.json.get("amount", 1.0)  
    
    account = accounts.find_one({"address": address})
    
    if not account:
        accounts.insert_one({
            "address": address,
            "mock_balance": float(amount),
            "is_ghost_account": True
        })
        return jsonify({
            "status": "success",
            "message": f"Received {amount} ETH to {address}",
            "balance": float(amount)
        })
    else:
        new_balance = account.get('mock_balance', 0) + float(amount)
        accounts.update_one(
            {"address": address},
            {"$set": {"mock_balance": new_balance}}
        )
        return jsonify({
            "status": "success",
            "message": f"Received {amount} ETH to {address}",
            "balance": new_balance
        })

@app.route('/api/transaction_history', methods=['GET'])
def get_transaction_history():
    """Get transaction history for a user"""
    user_id = request.args.get("user_id")
    address = request.args.get("address")
    
    user_transactions = list(transactions.find({
        "$or": [
            {"from_address": address},
            {"to_address": address}
        ]
    }).sort("timestamp", -1))
    
    # Format transactions for frontend
    formatted_transactions = []
    for tx in user_transactions:
        formatted_transactions.append({
            "id": str(tx["_id"]),
            "from_address": tx["from_address"],
            "to_address": tx["to_address"],
            "amount": tx["amount"],
            "amount_type": tx["amount_type"],
            "original_amount": tx.get("original_amount", tx["amount"]),
            "timestamp": tx["timestamp"],
            "status": tx["status"],
            "type": "sent" if tx["from_address"] == address else "received"
        })
    
    return jsonify({
        "status": "success",
        "transactions": formatted_transactions
    })


@app.route('/dashboard')
def dashboard():
    user_id = session.get("user_id")
    print(user_id)

    wallet_array = []
    accounts_data = accounts.find({"user_id": ObjectId(user_id)})
    print(accounts_data)
    for ed in accounts_data:
        wallet_array.append(ed['address'])
    
    print(wallet_array)

    selectedChain = "sepolia"

    wb = get_wallet_balance(wallet_array[0], user_id)
    usdp = float(get_eth_price_usd("ethereum")) * float(wb)

    data = {
        "user_id": user_id,
        "addresses": wallet_array,
        "selected_address": wallet_array[0],
        "selected_chain": selectedChain,
        "balance": wb,
        "usd": "{:.2f}".format(usdp)
    }

    return render_template('dashboard.html', data=data)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return redirect(url_for('index'))
    
    password = request.form['password']
    user_data = users.find_one({"password": password})
    if user_data is None:
        session['error'] = 'Incorrect password'
        return redirect(url_for('index'))
    
    session['user_id'] = str(user_data['_id'])
    session['password'] = str(password)
    
    return redirect(url_for('dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(port=5004, debug=True)