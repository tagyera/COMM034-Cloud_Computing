import re
import statistics
import sys
from collections import Counter

# Stop words from the Coursework file.
stop_words = {
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your",
    "yours", "yourself", "yourselves", "he", "him", "his", "himself", "she",
    "her", "hers", "herself", "it", "its", "itself", "they", "them", "their",
    "theirs", "themselves", "what", "which", "who", "whom", "this", "that",
    "these", "those", "am", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "having", "do", "does", "did", "doing", "a", "an",
    "the", "and", "but", "if", "or", "because", "as", "until", "while", "of",
    "at", "by", "for", "with", "about", "against", "between", "into",
    "through", "during", "before", "after", "above", "below", "to", "from",
    "up", "down", "in", "out", "on", "off", "over", "under", "again",
    "further", "then", "once", "here", "there", "when", "where", "why", "how",
    "all", "any", "both", "each", "few", "more", "most", "other", "some",
    "such", "no", "nor", "not", "only", "own", "same", "so", "than", "too",
    "very", "s", "t", "can", "will", "just", "don", "should", "now",
}

# Common titles whose full stop does not end a sentence ("Mr. Darcy").
abbreviations = {"mr.", "mrs.", "ms.", "dr.", "st."}

# Typographic characters changed to plain ASCII before analysis.
_TRANSLATE = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u02bc": "'",   # curly / modifier apostrophes
    "\u201c": '"', "\u201d": '"',                  # curly double quotes
    "\u2010": "-", "\u2011": "-",                  # unicode hyphens
})


# Helping functions


# Reads the file as text
def read_text_file(filename):
    with open(filename, encoding="utf-8-sig", errors="ignore") as f:
        return normalise(f.read())

# Unify line endings and typographic quotes/hyphens
def normalise(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").translate(_TRANSLATE)

# This function lower-case the text and return a list of words by dropping punctuation, digits and whitespace
def extract_words(text):
    text = text.lower()
    return re.findall(r"[a-z]+(?:'[a-z]+)*", text)


# Checks whether the word or the part before its apostrophe is a stop word or not
def check_stop_word(word):
    return word.split("'")[0] in stop_words

# Splits the text into sentences
def get_sentences(text):
    text = " ".join(text.split())                 # newlines -> single spaces
    pieces = re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"'])\s+", text)

    sentences = []
    current = ""
    for i, piece in enumerate(pieces):
        current = (current + " " + piece).strip()
        if not current:
            continue
        last_word = current.split()[-1].lower()
        next_piece = pieces[i + 1] if i + 1 < len(pieces) else ""
        if last_word in abbreviations:
            continue            # "Mr." -> not the end of a sentence
        if next_piece[:1].islower():
            continue            # '"Wait!" she cried.' -> one sentence
        sentences.append(current)
        current = ""
    if current:
        sentences.append(current)

    # Keep only sentences that contain at least one word.
    return [s for s in sentences if extract_words(s)]

def add_records(counter, n):
    """Top n as a list of {"word", "count"} records. Firestore cannot store
    a list of lists, and BigQuery loads this shape as a repeated record."""
    return [{"word": w, "count": c} for w, c in counter.most_common(n)]


# Word frequency analysis — Determine the 50 most frequently used words in the text file, excluding common stop words

def most_frequent_words(filename, n=50):
    words = extract_words(read_text_file(filename))
    counts = Counter(w for w in words if not check_stop_word(w))
    return add_records(counts, n)


# Sentence start words — Determine the 30 most frequently used words to start a sentence

def most_freq_word_start_sentence(filename, n=30):
    sentences = get_sentences(read_text_file(filename))
    first_words = Counter(extract_words(s)[0] for s in sentences)
    return add_records(first_words, n)


# Determine the mean, median and standard deviation of the lengths of the sentences
def stats_sentence_length(filename):
    """Mean, median and standard deviation of sentence length (in words)."""
    sentences = get_sentences(read_text_file(filename))
    lengths = [len(extract_words(s)) for s in sentences]
    if not lengths:
        return {"sentences": 0, "mean": 0, "median": 0, "std_dev": 0}
    return {
        "sentences": len(lengths),
        "mean": round(statistics.mean(lengths), 2),
        "median": statistics.median(lengths),
        # pstdev = population std dev, because we use every sentence in the file
        "std_dev": round(statistics.pstdev(lengths), 2),
    }

ANALYSES = {
    "top_words": most_frequent_words,
    "sentence_starts": most_freq_word_start_sentence,
    "sentence_lengths": stats_sentence_length,
}

def analyse_file(filename, analyses=tuple(ANALYSES)):
    """Run any combination of the three analyses, e.g.
    analyse_file("book.txt", ["top_words", "sentence_lengths"])."""
    return {name: ANALYSES[name](filename) for name in analyses}


if __name__ == "__main__":
    import json
    filename = sys.argv[1] if len(sys.argv) > 1 else "AStudyInScarlet.txt"
    print(json.dumps(analyse_file(filename), indent=2))