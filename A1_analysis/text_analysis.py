import re
from collections import Counter
import sys
import statistics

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


# Helping functions


# Reads the file as text
def read_file(filename):
    with open(filename, encoding="utf-8", errors="ignore") as f:
        return f.read()


# This function lower-case the text and return a list of words by dropping punctuation, digits and whitespace
def get_words(text):

    text = text.lower()
    return re.findall(r"[a-z]+(?:'[a-z]+)*", text)


# Checks whether the word or the part before its apostrophe is a stop word or not
def is_stop_word(word):
    return word.split("'")[0] in stop_words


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
    return [s for s in sentences if get_words(s)]


# Word frequency analysis — Determine the 50 most frequently used words in the text file, excluding common stop words

def top_words(filename, n=50):
    words = get_words(read_file(filename))
    counts = Counter(w for w in words if not is_stop_word(w))
    return counts.most_common(n)


# Sentence start words — Determine the 30 most frequently used words to start a sentence

def top_sentence_starts(filename, n=30):
    sentences = get_sentences(read_file(filename))
    first_words = [get_words(s)[0] for s in sentences]
    return Counter(first_words).most_common(n)


# Determine the mean, median and standard deviation of the lengths of the sentences
def sentence_length_stats(filename):
    """Mean, median and standard deviation of sentence length (in words)."""
    sentences = get_sentences(read_file(filename))
    lengths = [len(get_words(s)) for s in sentences]
    if not lengths:
        return {"sentences": 0, "mean": 0, "median": 0, "std_dev": 0}
    return {
        "sentences": len(lengths),
        "mean": round(statistics.mean(lengths), 2),
        "median": statistics.median(lengths),
        # pstdev = population std dev, because we use every sentence in the file
        "std_dev": round(statistics.pstdev(lengths), 2),
    }

print("Top 50 words:", top_words("AStudyInScarlet.txt"))
print("\nTop 30 sentence starts:", top_sentence_starts("AStudyInScarlet.txt"))
print("\nSentence length stats:", sentence_length_stats("AStudyInScarlet.txt"))