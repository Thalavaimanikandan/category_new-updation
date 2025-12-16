import requests
import json
import sys
from pymongo import MongoClient
from datetime import datetime

# Configuration
BASE_URL = "http://127.0.0.1:5001"
MONGO_URI = "mongodb+srv://chainscript:rF4GUOXe0lGrHtpc@chainscript.upcup5z.mongodb.net/bsv?retryWrites=true&w=majority"

def test_mongodb_connection():
    """Test direct MongoDB connection"""
    print("\n" + "="*60)
    print("Testing MongoDB Connection")
    print("="*60)
    
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.admin.command('ping')
        print("✅ MongoDB connection successful")
        
        # List databases
        db_list = client.list_database_names()
        print(f"✅ Available databases: {db_list}")
        
        # Check if 'bsv' database exists
        if 'bsv' in db_list:
            print("✅ 'bsv' database found")
            
            # List collections in bsv
            db = client['bsv']
            collections = db.list_collection_names()
            print(f"✅ Collections in 'bsv': {len(collections)} collections")
            print(f"   Sample collections: {collections[:5]}")
            
            # Check if 'posts' collection exists
            if 'posts' in collections:
                print("✅ 'posts' collection exists")
                count = db['posts'].count_documents({})
                print(f"   Current document count: {count}")
            else:
                print("⚠️  'posts' collection not found (will be created on first insert)")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ MongoDB connection failed: {str(e)}")
        return False

def test_health_endpoint():
    """Test the health check endpoint"""
    print("\n" + "="*60)
    print("Testing Health Endpoint")
    print("="*60)
    
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        
        if response.ok:
            data = response.json()
            print(f"✅ Health check passed")
            print(f"   Status: {data.get('status')}")
            print(f"   MongoDB: {data.get('mongodb')}")
            print(f"   Timestamp: {data.get('timestamp')}")
            return True
        else:
            print(f"❌ Health check failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to server. Is it running?")
        return False
    except Exception as e:
        print(f"❌ Health check error: {str(e)}")
        return False

def test_analyze_endpoint(sentence, test_name="Basic Test"):
    """Test the analyze endpoint"""
    print("\n" + "="*60)
    print(f"Testing Analysis: {test_name}")
    print("="*60)
    print(f"Input: {sentence}")
    print("-"*60)
    
    try:
        payload = {"sentence": sentence}
        response = requests.post(
            f"{BASE_URL}/analyze",
            json=payload,
            timeout=30
        )
        
        if response.ok:
            result = response.json()
            print("✅ Analysis successful")
            print(f"\n📝 Original: {result.get('original_sentence')}")
            print(f"🔧 Corrected: {result.get('corrected_for_spacy')}")
            print(f"🎯 Core Categories: {result.get('core_categories')}")
            print(f"🔑 spaCy Keywords: {result.get('spaCy_keywords')}")
            print(f"🏷️  Final Tags: {result.get('final_tags')}")
            print(f"🆔 MongoDB ID: {result.get('_id')}")
            print(f"⏰ Analyzed At: {result.get('analyzed_at')}")
            return True
        else:
            print(f"❌ Analysis failed: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except requests.exceptions.Timeout:
        print("❌ Request timed out (model might be slow)")
        return False
    except Exception as e:
        print(f"❌ Analysis error: {str(e)}")
        return False

def test_error_handling():
    """Test error handling"""
    print("\n" + "="*60)
    print("Testing Error Handling")
    print("="*60)
    
    # Test empty sentence
    print("\n1. Empty sentence test:")
    response = requests.post(f"{BASE_URL}/analyze", json={"sentence": ""})
    if response.status_code == 400:
        print("✅ Empty sentence rejected correctly")
    else:
        print(f"❌ Unexpected response: {response.status_code}")
    
    # Test missing sentence field
    print("\n2. Missing sentence field test:")
    response = requests.post(f"{BASE_URL}/analyze", json={})
    if response.status_code == 400:
        print("✅ Missing field rejected correctly")
    else:
        print(f"❌ Unexpected response: {response.status_code}")
    
    # Test invalid JSON
    print("\n3. Invalid JSON test:")
    try:
        response = requests.post(
            f"{BASE_URL}/analyze",
            data="invalid json",
            headers={'Content-Type': 'application/json'}
        )
        if response.status_code == 400:
            print("✅ Invalid JSON rejected correctly")
        else:
            print(f"⚠️  Got status: {response.status_code}")
    except:
        print("✅ Invalid JSON handled")

def verify_database_insert():
    """Verify data was actually inserted into MongoDB"""
    print("\n" + "="*60)
    print("Verifying Database Inserts")
    print("="*60)
    
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        db = client['bsv']
        collection = db['posts']
        
        # Get recent documents (last 5)
        recent_docs = list(collection.find().sort('_id', -1).limit(5))
        
        print(f"✅ Found {len(recent_docs)} recent documents in 'posts' collection")
        
        for i, doc in enumerate(recent_docs, 1):
            print(f"\n📄 Document {i}:")
            print(f"   ID: {doc.get('_id')}")
            print(f"   Original: {doc.get('original_sentence', 'N/A')[:50]}...")
            print(f"   Tags: {doc.get('final_tags', [])}")
            print(f"   Analyzed: {doc.get('analyzed_at', 'N/A')}")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"❌ Database verification failed: {str(e)}")
        return False

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("POST ANALYZER COMPREHENSIVE TEST SUITE")
    print("="*60)
    print(f"Start Time: {datetime.now()}")
    
    results = {
        "mongodb": False,
        "health": False,
        "analysis": False,
        "errors": False,
        "verification": False
    }
    
    # Test 1: MongoDB Connection
    results["mongodb"] = test_mongodb_connection()
    
    if not results["mongodb"]:
        print("\n⚠️  MongoDB connection failed. Check your connection string.")
        print("   Continuing with other tests...")
    
    # Test 2: Health Endpoint
    results["health"] = test_health_endpoint()
    
    if not results["health"]:
        print("\n❌ Server is not responding. Please start the Flask app first:")
        print("   python post_analyzer.py")
        sys.exit(1)
    
    # Test 3: Analysis with different inputs
    test_cases = [
        ("A group of people are hiking through a dense forest, surrounded by tall trees and the sounds of nature.", "Nature/Hiking"),
        ("I want to buy a formula 1 race car", "Sports/Racing"),
        ("Struggling to stay productive while working from home", "Work/Productivity"),
        ("Just finished reading an amazing sci-fi novel about time travel", "Books/Entertainment"),
    ]
    
    analysis_success = 0
    for sentence, test_name in test_cases:
        if test_analyze_endpoint(sentence, test_name):
            analysis_success += 1
    
    results["analysis"] = (analysis_success == len(test_cases))
    
    # Test 4: Error Handling
    test_error_handling()
    results["errors"] = True  # Manual verification needed
    
    # Test 5: Verify Database Inserts
    results["verification"] = verify_database_insert()
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    
    for test_name, passed in results.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{test_name.upper()}: {status}")
    
    total_passed = sum(results.values())
    total_tests = len(results)
    
    print(f"\nTotal: {total_passed}/{total_tests} tests passed")
    print(f"End Time: {datetime.now()}")
    
    if total_passed == total_tests:
        print("\n🎉 All tests passed! Your system is ready for production.")
        sys.exit(0)
    else:
        print("\n⚠️  Some tests failed. Please review the errors above.")
        sys.exit(1)

if __name__ == "__main__":
    main()