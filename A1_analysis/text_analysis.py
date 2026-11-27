import re
from collections import Counter
import sys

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


# Word frequency analysis — Determine the 50 most frequently used words in the text file, excluding common stop words


def top_words(filename, n=50):
    words = get_words(read_file(filename))
    counts = Counter(w for w in words if not is_stop_word(w))
    return counts.most_common(n)


print("Top 50 words:", top_words("AStudyInScarlet.txt"))
