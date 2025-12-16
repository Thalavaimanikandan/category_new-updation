from flask import Flask, request, jsonify
from llama_cpp import Llama
from difflib import SequenceMatcher
import spacy
import enchant
from pymongo import MongoClient
from bson import ObjectId
import os
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PostAnalyzer:
    def __init__(self, model_path, mongo_uri, mongo_db_name):
        try:
            # Load LLaMA model
            logger.info(f"Loading LLaMA model from {model_path}")
            self.llm = Llama(
                model_path=model_path,
                n_ctx=4096,
                temperature=0.2,
                verbose=False
            )
            logger.info("LLaMA model loaded successfully")
            
            # spaCy model
            logger.info("Loading spaCy model")
            self.nlp = spacy.load("en_core_web_lg")
            self.dict_checker = enchant.Dict("en_US")
            logger.info("spaCy model loaded successfully")

            # MongoDB client
            logger.info("Connecting to MongoDB")
            self.mongo_uri = mongo_uri
            self.mongo_client = MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000)
            
            # Test connection
            self.mongo_client.admin.command('ping')
            logger.info("MongoDB connection successful")
            
            self.db = self.mongo_client[mongo_db_name]

            # Few-shot prompt
            self.FEW_SHOT_PROMPT = """
You are an expert assistant that analyzes user posts and extracts only the 3 most relevant high-level core categories for the content.

Examples:

Post: "I want to buy a formula 1 race car"
Core Categories: sports, car race, statement

Post: "Had an amazing trekking experience in the Himalayas"
Core Categories: travel, adventure, nature

Post: "Struggling to stay productive while working from home"
Core Categories: productivity, work, lifestyle

Now analyze the following:

Post: "{post}"
Core Categories:"""

        except Exception as e:
            logger.error(f"Initialization error: {str(e)}")
            raise

    # --- Utility functions ---
    def clean_text_list(self, text_list):
        """Clean and normalize text list"""
        return [x.strip().lower() for x in text_list if x.strip()]

    def correct_spelling(self, text):
        """Correct spelling mistakes in text"""
        try:
            words = text.split()
            corrected = [
                self.dict_checker.suggest(word)[0]
                if not self.dict_checker.check(word) and self.dict_checker.suggest(word)
                else word
                for word in words
            ]
            return " ".join(corrected)
        except Exception as e:
            logger.warning(f"Spelling correction failed: {str(e)}, returning original text")
            return text

    def extract_nouns_and_proper_nouns(self, text):
        """Extract nouns and proper nouns using spaCy"""
        try:
            doc = self.nlp(text)
            return [token.text.lower() for token in doc if token.pos_ in ("NOUN", "PROPN") and not token.is_stop]
        except Exception as e:
            logger.error(f"NER extraction failed: {str(e)}")
            return []

    def deduplicate_and_fill(self, categories, desired_count=3, threshold=0.75):
        """Remove duplicates and ensure desired count"""
        final = []
        for cat in categories:
            keep = True
            for i, existing in enumerate(final):
                ratio = SequenceMatcher(None, cat, existing).ratio()
                if ratio >= threshold or cat in existing or existing in cat:
                    if len(cat) > len(existing):
                        final[i] = cat
                    keep = False
                    break
            if keep:
                final.append(cat)
            if len(final) == desired_count:
                break
        
        # Fill remaining slots if needed
        for cat in categories:
            if cat not in final:
                final.append(cat)
            if len(final) == desired_count:
                break
        
        return final[:desired_count]

    # --- Core analysis functions ---
    def get_core_context(self, post: str) -> list:
        """Get core categories from LLM"""
        try:
            prompt = self.FEW_SHOT_PROMPT.format(post=post)
            self.llm.reset()
            output = self.llm(
                prompt,
                max_tokens=100,
                temperature=0.0,
                top_p=1.0,
                repeat_penalty=1.0,
                stop=["\nPost:", "\npost:", "\nNow analyze", "\nExamples"]
            )
            response_text = output["choices"][0]["text"].strip()
            
            # Parse and clean categories
            categories = self.clean_text_list(response_text.split(","))
            
            # Validate we have at least some categories
            if not categories:
                logger.warning("LLM returned no categories, using fallback")
                return ["general", "content", "post"]
            
            return self.deduplicate_and_fill(categories, desired_count=3)
            
        except Exception as e:
            logger.error(f"LLM processing failed: {str(e)}")
            # Fallback categories
            return ["general", "content", "post"]

    def get_top_important_keywords(self, core_categories, keywords, top_n=6, similarity_threshold=0.8):
        """Filter and rank keywords based on relevance"""
        try:
            core_docs = [self.nlp(cat) for cat in core_categories]
            selected = []
            seen = []

            for kw in keywords:
                kw_doc = self.nlp(kw)

                # Skip if too similar to core categories
                if any(kw_doc.similarity(core_doc) >= similarity_threshold for core_doc in core_docs):
                    continue

                # Skip if too similar to already selected
                if any(kw_doc.similarity(self.nlp(existing)) >= similarity_threshold for existing in seen):
                    continue

                # Skip generic/short terms
                if len(kw) <= 2 or kw.lower() in {"thing", "people", "person", "area", "way", "time", "life"}:
                    continue

                # Skip low-quality vectors
                if kw_doc.vector_norm < 2.0:
                    continue

                selected.append(kw)
                seen.append(kw)

                if len(selected) == top_n:
                    break

            return selected
        except Exception as e:
            logger.error(f"Keyword filtering failed: {str(e)}")
            return keywords[:top_n] if keywords else []

    def analyze_sentence(self, sentence):
        """Main analysis pipeline"""
        try:
            # Step 1: Get core categories from LLM
            core_categories = self.get_core_context(sentence)
            
            # Step 2: Light spelling correction
            corrected_sentence = self.correct_spelling(sentence)
            
            # Step 3: Extract nouns and proper nouns
            noun_terms = self.extract_nouns_and_proper_nouns(corrected_sentence)
            
            # Step 4: Filter top keywords
            top_keywords = self.get_top_important_keywords(core_categories, noun_terms, top_n=6)

            # Step 5: Merge into final tags (max 9)
            final_tags = list(core_categories)
            for kw in top_keywords:
                if len(final_tags) == 9:
                    break
                if not any(self.nlp(kw).similarity(self.nlp(existing)) >= 0.8 for existing in final_tags):
                    final_tags.append(kw)

            return {
                "original_sentence": sentence,
                "corrected_for_spacy": corrected_sentence,
                "core_categories": core_categories,
                "spaCy_keywords": top_keywords,
                "final_tags": final_tags,
                "analyzed_at": datetime.utcnow().isoformat()
            }
        except Exception as e:
            logger.error(f"Analysis failed: {str(e)}")
            raise

    def save_to_mongo(self, collection_name, analysis_result):
        """Save analysis result to MongoDB"""
        try:
            collection = self.db[collection_name]
            result = collection.insert_one(analysis_result)
            # Convert ObjectId to string for JSON serialization
            analysis_result["_id"] = str(result.inserted_id)
            logger.info(f"Saved to MongoDB with ID: {analysis_result['_id']}")
            return analysis_result
        except Exception as e:
            logger.error(f"MongoDB save failed: {str(e)}")
            raise

    @staticmethod
    def serialize_doc(doc):
        """Convert MongoDB ObjectId to string for JSON serialization"""
        for k, v in doc.items():
            if isinstance(v, ObjectId):
                doc[k] = str(v)
        return doc

# Initialize Flask app
app = Flask(__name__)

# Load configuration from environment variables
MODEL_PATH = os.getenv("MODEL_PATH", "/home/thalavai-manikandan/models/tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf")
MONGO_URI = os.getenv("MONGO_URI", "mongodb+srv://chainscript:rF4GUOXe0lGrHtpc@chainscript.upcup5z.mongodb.net/bsv?retryWrites=true&w=majority")
MONGO_DB = os.getenv("MONGO_DB", "bsv")

# Initialize analyzer
try:
    analyzer = PostAnalyzer(
        model_path=MODEL_PATH,
        mongo_uri=MONGO_URI,
        mongo_db_name=MONGO_DB
    )
    logger.info("PostAnalyzer initialized successfully")
except Exception as e:
    logger.critical(f"Failed to initialize PostAnalyzer: {str(e)}")
    raise

@app.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint"""
    try:
        # Test MongoDB connection
        analyzer.mongo_client.admin.command('ping')
        return jsonify({
            "status": "healthy",
            "mongodb": "connected",
            "timestamp": datetime.utcnow().isoformat()
        }), 200
    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.utcnow().isoformat()
        }), 503

@app.route("/analyze", methods=["POST"])
def analyze_post():
    """Main analysis endpoint"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "Invalid JSON payload"}), 400
        
        sentence = data.get("sentence", "").strip()

        if not sentence:
            return jsonify({"error": "Please provide a valid sentence."}), 400

        if len(sentence) > 5000:
            return jsonify({"error": "Sentence too long. Maximum 5000 characters."}), 400

        # Analyze the sentence
        result = analyzer.analyze_sentence(sentence)

        # Save to MongoDB
        result = analyzer.save_to_mongo("posts", result)

        return jsonify(result), 200
        
    except Exception as e:
        logger.error(f"Analysis endpoint error: {str(e)}")
        return jsonify({
            "error": "Analysis failed",
            "message": str(e)
        }), 500

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False)  # Set debug=False for production