"""Built-in starter questions the offline assistant uses to draft new items.

Each entry: (topic, difficulty, qtype, text, choices, answer). None of these are in
sample_data/sample_questions.csv, and the assistant skips any that are already in the bank.
For multiple choice the correct answer is listed first; the Add question form keeps the
order, and the test generator shuffles choices for every printed set anyway.
"""

STARTER_QUESTIONS = [
    # ---------------------------------------------------------------- Data Types
    ("Data Types", "easy", "mcq", "What is the data type of the value \"42\" (with quotes)?",
     ["str", "int", "float", "bool"], "str"),
    ("Data Types", "easy", "mcq", "Which function converts the string \"12\" to a whole number?",
     ["int()", "str()", "float()", "num()"], "int()"),
    ("Data Types", "easy", "tf", "The value None is the same as 0 in Python.", [], "False"),
    ("Data Types", "medium", "mcq", "What does \"ab\" * 3 evaluate to?",
     ["\"ababab\"", "\"ab3\"", "TypeError", "\"aaabbb\""], "\"ababab\""),
    ("Data Types", "medium", "mcq", "What is the result of bool(\"\")?",
     ["False", "True", "None", "Error"], "False"),
    ("Data Types", "medium", "short", "Which built-in function returns the absolute value of a number?", [], "abs()"),
    ("Data Types", "hard", "mcq", "What does 2 ** 3 ** 2 evaluate to?",
     ["512", "64", "36", "18"], "512"),
    ("Data Types", "hard", "tf", "int(3.9) rounds the value to 4.", [], "False"),

    # ---------------------------------------------------------------- Control Flow
    ("Control Flow", "easy", "mcq", "Which keyword checks another condition after an if?",
     ["elif", "elseif", "else if", "then"], "elif"),
    ("Control Flow", "easy", "tf", "Python uses indentation to mark the body of a loop.", [], "True"),
    ("Control Flow", "medium", "mcq", "What does range(5) produce when looped over?",
     ["0, 1, 2, 3, 4", "1, 2, 3, 4, 5", "0, 1, 2, 3, 4, 5", "5"], "0, 1, 2, 3, 4"),
    ("Control Flow", "medium", "short", "Which statement does nothing and is used as a placeholder?", [], "pass"),
    ("Control Flow", "medium", "mcq", "How many times does while x < 3: x += 1 run when x starts at 0?",
     ["3", "2", "4", "Forever"], "3"),
    ("Control Flow", "hard", "mcq", "Which statement best describes 'x if cond else y'?",
     ["A conditional expression that returns x or y", "A loop", "A syntax error", "A function call"],
     "A conditional expression that returns x or y"),
    ("Control Flow", "hard", "tf", "The finally block of a try statement runs even when an exception is raised.", [], "True"),

    # ---------------------------------------------------------------- Lists and Dictionaries
    ("Lists and Dictionaries", "easy", "mcq", "What index does the first item of a list have?",
     ["0", "1", "-1", "It has no index"], "0"),
    ("Lists and Dictionaries", "easy", "short", "Which function returns the number of items in a list?", [], "len()"),
    ("Lists and Dictionaries", "medium", "mcq", "What does [1, 2, 3, 4][1:3] return?",
     ["[2, 3]", "[1, 2, 3]", "[2, 3, 4]", "[1, 2]"], "[2, 3]"),
    ("Lists and Dictionaries", "medium", "mcq", "Which method removes and returns the last item of a list?",
     ["pop()", "remove()", "del()", "discard()"], "pop()"),
    ("Lists and Dictionaries", "medium", "tf", "Tuples can be used as dictionary keys.", [], "True"),
    ("Lists and Dictionaries", "hard", "mcq", "What does {k: v for k, v in [(1, 'a'), (1, 'b')]} produce?",
     ["{1: 'b'}", "{1: 'a'}", "{1: ['a', 'b']}", "KeyError"], "{1: 'b'}"),
    ("Lists and Dictionaries", "hard", "tf", "sorted(my_list) changes my_list in place.", [], "False"),

    # ---------------------------------------------------------------- Functions
    ("Functions", "easy", "mcq", "What is the value called that you pass into a function when calling it?",
     ["An argument", "A return", "A module", "A loop"], "An argument"),
    ("Functions", "easy", "tf", "A function can be called more than once.", [], "True"),
    ("Functions", "medium", "mcq", "What is **kwargs used for?",
     ["Any number of keyword arguments", "Any number of positional arguments", "Exponents", "Global variables"],
     "Any number of keyword arguments"),
    ("Functions", "medium", "tf", "Default parameter values are evaluated once, when the function is defined.", [], "True"),
    ("Functions", "medium", "short", "Which keyword lets a function change a variable defined outside all functions?", [], "global"),
    ("Functions", "hard", "mcq", "What does a function that uses yield return when called?",
     ["A generator", "A list", "None", "A tuple"], "A generator"),
    ("Functions", "hard", "mcq", "What does f(*[1, 2, 3]) do for def f(a, b, c)?",
     ["Passes 1, 2, 3 as a, b, c", "Passes one list to a", "Raises TypeError", "Multiplies the list"],
     "Passes 1, 2, 3 as a, b, c"),

    # ---------------------------------------------------------------- Classes and Objects
    ("Classes and Objects", "easy", "mcq", "What is an object created from a class called?",
     ["An instance", "A module", "A method", "A package"], "An instance"),
    ("Classes and Objects", "easy", "tf", "A method is a function defined inside a class.", [], "True"),
    ("Classes and Objects", "medium", "mcq", "What does the first parameter self refer to in a method?",
     ["The object the method was called on", "The class name", "The parent class", "A global variable"],
     "The object the method was called on"),
    ("Classes and Objects", "medium", "short", "Which built-in function checks if an object is an instance of a class?", [], "isinstance()"),
    ("Classes and Objects", "hard", "mcq", "Which method lets you compare two objects with ==?",
     ["__eq__", "__cmp__", "__equal__", "__same__"], "__eq__"),
    ("Classes and Objects", "hard", "tf", "A subclass can override a method of its parent class.", [], "True"),

    # ---------------------------------------------------------------- File I/O
    ("File I/O", "easy", "mcq", "Which mode opens a file to add text at the end?",
     ["a", "r", "w", "x"], "a"),
    ("File I/O", "easy", "tf", "You should close a file after you finish using it.", [], "True"),
    ("File I/O", "medium", "mcq", "Which method reads all lines of a file into a list?",
     ["readlines()", "read()", "readline()", "lines()"], "readlines()"),
    ("File I/O", "medium", "short", "Which exception is raised when opening a file that does not exist for reading?", [], "FileNotFoundError"),
    ("File I/O", "hard", "mcq", "Which module turns a Python dict into a JSON string?",
     ["json", "csv", "pickle", "os"], "json"),
    ("File I/O", "hard", "tf", "Opening a file in \"x\" mode fails if the file already exists.", [], "True"),
]

# Words instructors may use for a topic, mapped to the starter topic names.
TOPIC_ALIASES = {
    "loop": "Control Flow", "loops": "Control Flow", "if statement": "Control Flow",
    "conditional": "Control Flow", "list": "Lists and Dictionaries",
    "lists": "Lists and Dictionaries", "dict": "Lists and Dictionaries",
    "dictionary": "Lists and Dictionaries", "dictionaries": "Lists and Dictionaries",
    "file": "File I/O", "files": "File I/O", "class": "Classes and Objects",
    "classes": "Classes and Objects", "oop": "Classes and Objects", "object": "Classes and Objects",
    "objects": "Classes and Objects", "function": "Functions", "string": "Data Types",
    "strings": "Data Types", "types": "Data Types", "variables": "Data Types",
}
