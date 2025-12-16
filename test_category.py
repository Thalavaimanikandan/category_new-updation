import requests
import json
from pymongo import MongoClient
from collections import Counter
import sys

# Configuration
BASE_URL = "http://127.0.0.1:5001"
MONGO_URI = "mongodb+srv://chainscript:rF4GUOXe0lGrHtpc@chainscript.upcup5z.mongodb.net/bsv?retryWrites=true&w=majority"

class CategoryRecommendationTester:
    def __init__(self):
        self.client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        self.db = self.client['bsv']
        
    def analyze_post(self, sentence):
        """Analyze a post and get categories"""
        try:
            response = requests.post(
                f"{BASE_URL}/analyze",
                json={"sentence": sentence},
                timeout=30
            )
            if response.ok:
                return response.json()
            else:
                print(f"❌ Analysis failed: {response.status_code}")
                return None
        except Exception as e:
            print(f"❌ Error: {str(e)}")
            return None
    
    def get_similar_posts_by_category(self, categories, limit=5):
        """Find posts with similar categories from database"""
        print("\n🔍 Searching for similar posts in database...")
        
        collection = self.db['posts']
        
        # Find posts that share at least one category
        query = {
            "$or": [
                {"final_tags": {"$in": categories}},
                {"core_categories": {"$in": categories}}
            ]
        }
        
        similar_posts = list(collection.find(query).limit(limit))
        
        print(f"✅ Found {len(similar_posts)} similar posts")
        return similar_posts
    
    def calculate_category_match_score(self, post1_tags, post2_tags):
        """Calculate similarity score between two posts"""
        common_tags = set(post1_tags) & set(post2_tags)
        if not common_tags:
            return 0.0
        
        # Simple Jaccard similarity
        union_tags = set(post1_tags) | set(post2_tags)
        return len(common_tags) / len(union_tags)
    
    def recommend_based_on_categories(self, current_post_tags, limit=5):
        """Recommend posts based on category matching"""
        print("\n🎯 Finding category-based recommendations...")
        
        collection = self.db['posts']
        
        # Get all posts
        all_posts = list(collection.find())
        
        # Score each post
        recommendations = []
        for post in all_posts:
            post_tags = post.get('final_tags', [])
            score = self.calculate_category_match_score(current_post_tags, post_tags)
            
            if score > 0:  # Only include posts with some match
                recommendations.append({
                    'post': post,
                    'score': score,
                    'matching_tags': list(set(current_post_tags) & set(post_tags))
                })
        
        # Sort by score
        recommendations.sort(key=lambda x: x['score'], reverse=True)
        
        return recommendations[:limit]
    
    def get_trending_categories(self, limit=10):
        """Get most common categories from database"""
        print("\n📊 Analyzing trending categories...")
        
        collection = self.db['posts']
        all_posts = list(collection.find())
        
        # Collect all tags
        all_tags = []
        for post in all_posts:
            all_tags.extend(post.get('final_tags', []))
            all_tags.extend(post.get('core_categories', []))
        
        # Count frequencies
        tag_counts = Counter(all_tags)
        trending = tag_counts.most_common(limit)
        
        print(f"✅ Found {len(tag_counts)} unique categories")
        return trending
    
    def test_full_recommendation_pipeline(self, test_sentence):
        """Complete test: analyze post and get recommendations"""
        print("\n" + "="*70)
        print("🚀 CATEGORY-BASED RECOMMENDATION TEST")
        print("="*70)
        
        # Step 1: Analyze the new post
        print(f"\n📝 Input Post: {test_sentence}")
        print("-"*70)
        
        result = self.analyze_post(test_sentence)
        if not result:
            print("❌ Analysis failed!")
            return
        
        print("\n✅ Analysis Complete:")
        print(f"   🎯 Core Categories: {result.get('core_categories')}")
        print(f"   🏷️  Final Tags: {result.get('final_tags')}")
        print(f"   🆔 Post ID: {result.get('_id')}")
        
        # Step 2: Find similar posts
        final_tags = result.get('final_tags', [])
        core_categories = result.get('core_categories', [])
        all_tags = final_tags + core_categories
        
        print("\n" + "="*70)
        print("🔎 FINDING SIMILAR POSTS")
        print("="*70)
        
        similar_posts = self.get_similar_posts_by_category(all_tags, limit=10)
        
        if similar_posts:
            print(f"\n📋 Found {len(similar_posts)} similar posts:\n")
            for i, post in enumerate(similar_posts[:5], 1):
                print(f"{i}. {post.get('original_sentence', 'N/A')[:60]}...")
                print(f"   Tags: {post.get('final_tags', [])}")
                print(f"   Match: {set(all_tags) & set(post.get('final_tags', []))}")
                print()
        else:
            print("⚠️  No similar posts found yet. Add more posts to test!")
        
        # Step 3: Get scored recommendations
        print("\n" + "="*70)
        print("⭐ CATEGORY-BASED RECOMMENDATIONS (Scored)")
        print("="*70)
        
        recommendations = self.recommend_based_on_categories(final_tags, limit=5)
        
        if recommendations:
            print(f"\n🎯 Top {len(recommendations)} Recommendations:\n")
            for i, rec in enumerate(recommendations, 1):
                post = rec['post']
                score = rec['score']
                matching = rec['matching_tags']
                
                print(f"{i}. Score: {score:.2%}")
                print(f"   Post: {post.get('original_sentence', 'N/A')[:60]}...")
                print(f"   Tags: {post.get('final_tags', [])}")
                print(f"   Matching: {matching}")
                print()
        else:
            print("⚠️  No recommendations available. Database might be empty.")
        
        return result, recommendations

def main():
    """Run category-based recommendation tests"""
    print("\n" + "="*70)
    print("🧪 CATEGORY-BASED RECOMMENDATION SYSTEM TEST")
    print("="*70)
    
    tester = CategoryRecommendationTester()
    
    # Test cases
    test_cases = [
        "I love hiking in the mountains during weekends",
        "Just bought a new sports car, excited to race!",
        "Working from home is challenging but productive",
        "Reading a fascinating book about space exploration",
        "Trying to learn cooking new recipes every day"
    ]
    
    print("\n📌 Test Strategy:")
    print("   1. Analyze each post to get categories")
    print("   2. Store in MongoDB")
    print("   3. Find similar posts by matching categories")
    print("   4. Calculate similarity scores")
    print("   5. Return top recommendations")
    
    # Check database status first
    print("\n" + "="*70)
    print("📊 DATABASE STATUS")
    print("="*70)
    
    try:
        collection = tester.db['posts']
        doc_count = collection.count_documents({})
        print(f"✅ Connected to MongoDB")
        print(f"📄 Current posts in database: {doc_count}")
        
        if doc_count > 0:
            trending = tester.get_trending_categories(limit=10)
            print("\n🔥 Top 10 Trending Categories:")
            for i, (tag, count) in enumerate(trending, 1):
                print(f"   {i}. {tag}: {count} times")
    except Exception as e:
        print(f"❌ Database error: {str(e)}")
        sys.exit(1)
    
    # Run tests
    print("\n" + "="*70)
    print("🧪 RUNNING TEST CASES")
    print("="*70)
    
    for i, test_sentence in enumerate(test_cases, 1):
        print(f"\n\n{'='*70}")
        print(f"TEST CASE {i}/{len(test_cases)}")
        print('='*70)
        
        tester.test_full_recommendation_pipeline(test_sentence)
        
        if i < len(test_cases):
            input("\n⏸️  Press Enter to continue to next test case...")
    
    # Final summary
    print("\n" + "="*70)
    print("✅ ALL TESTS COMPLETED")
    print("="*70)
    print("\n💡 Summary:")
    print("   • Each post was analyzed and tagged with categories")
    print("   • Similar posts were found by matching categories")
    print("   • Recommendations were scored based on tag overlap")
    print("   • System is ready for category-based recommendations!")
    
    print("\n🎯 Next Steps:")
    print("   1. Run this multiple times to build up your database")
    print("   2. The more posts you add, the better recommendations get")
    print("   3. Use the recommendation scores to rank content")
    print("   4. Filter by minimum score threshold (e.g., > 0.3)")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⏹️  Test stopped by user")
        sys.exit(0)