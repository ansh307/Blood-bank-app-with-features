from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import json
import random
import nltk
from nltk.corpus import wordnet
from nltk.stem import WordNetLemmatizer
from nltk.corpus import stopwords
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
import string

# Download necessary NLTK resources (run once)
nltk.download('punkt')
nltk.download('wordnet')
nltk.download('omw-1.4')
nltk.download('stopwords')

lemmatizer = WordNetLemmatizer()
stop_words = set(stopwords.words('english'))

def preprocess(text):
    text = text.lower()
    text = text.translate(str.maketrans('', '', string.punctuation))
    tokens = nltk.word_tokenize(text)
    tokens = [lemmatizer.lemmatize(w) for w in tokens if w not in stop_words]
    return " ".join(tokens)

def get_synonyms(word):
    synonyms = set()
    for syn in wordnet.synsets(word):
        for lemma in syn.lemmas():
            synonyms.add(lemma.name())
    return list(synonyms)

def expand_with_synonyms(text):
    tokens = nltk.word_tokenize(preprocess(text)) # Preprocess before tokenizing for synonyms
    expanded = set(tokens)
    for word in tokens:
        expanded.update(get_synonyms(word)[:2])
    return " ".join(expanded)

# Load and preprocess intents
with open("intents.json", "r", encoding="utf-8") as f:
    intents = json.load(f)

patterns, tags = [], []
tag_to_responses = {}
contextual_data = {}

for intent in intents:
    tag_to_responses[intent["tag"]] = intent.get("responses", [])
    for pattern in intent["patterns"]:
        patterns.append(pattern)
        tags.append(intent["tag"])
    if intent.get("context_set"):
        contextual_data[intent["tag"]] = intent["context_set"]

# Preprocess and expand patterns
processed_patterns = [preprocess(p) for p in patterns]
expanded_patterns = [expand_with_synonyms(p) for p in processed_patterns] # Expand after preprocessing

# Vectorization & training
vectorizer = TfidfVectorizer()
x = vectorizer.fit_transform(expanded_patterns)
clf = LogisticRegression()
clf.fit(x, tags)

# FastAPI app setup
app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Message(BaseModel):
    user_id: str
    text: str

session_context = {}

@app.post("/chat")
def get_response(msg: Message):
    user_input = msg.text
    user_id = msg.user_id or "default"
    processed_input = expand_with_synonyms(user_input) # Expand user input

    vec = vectorizer.transform([preprocess(user_input)]) # Preprocess user input for vectorization
    probabilities = clf.predict_proba(vec)[0]
    max_prob = max(probabilities)
    predicted_index = probabilities.argmax()
    tag = clf.classes_[predicted_index]

    # if max_prob < 0.6:
    #     return {"response": "I'm not sure what you meant. Could you please clarify?"}

    context = session_context.get(user_id)

    for intent in intents:
        if intent["tag"] == tag:
            if "context_filter" in intent and context not in intent["context_filter"]:
                continue
            if "context_set" in intent:
                session_context[user_id] = intent["context_set"]
            return {"response": random.choice(tag_to_responses[tag])}

    return {"response": "I didn't quite understand that. Can you rephrase?"}