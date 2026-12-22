# JusticeLens

**Sorts the record. Does not decide.**

<img width="1500" height="781" alt="Gill_Fig5_JusticeLens_Demo_Screenshot" src="https://github.com/user-attachments/assets/465e17ef-3d05-4f97-8842-aea51b3ac2c3" />


## What it is

JusticeLens is a small Python program I built for my capstone research project at Capilano University.

It reads court decisions, which are the written explanations judges publish after deciding a case, and shows side by side how different courts described and used the same evidence.

## Why I built it

When someone disagrees with a court's decision, they can **appeal**: ask a higher court to review it. The higher court then checks whether the first court used the evidence properly.

Some people suggest letting AI help by recommending an answer. My research found a problem with that: when a judge sees a recommended answer first, it can pull them toward it before they have thought the case through.

So I built a tool that does the opposite. Instead of giving an answer, it organizes the information and leaves the decision to the judge.

## What it does

1. **Splits** each court decision into its numbered paragraphs. Canadian court decisions number every paragraph, so each one can be found and cited exactly.
2. **Labels** each paragraph by looking for clue words:
   - **W** — a summary of what a witness or expert said (clues like "testified" or "her evidence")
   - **A** — an argument made by one side of the case (clues like "submits" or "argues")
   - **R** — the court's own reasoning (clues like "I find" or "in my view")
   - If the clue words don't give a clear answer, the paragraph is marked **Not sorted** instead of guessing.
3. **Connects** the decisions:
   - Shows every paragraph about one topic side by side, with one column for each court.
   - When a higher court mentions a specific paragraph of the earlier decision (for example, "paragraph 82"), it links the two and shows the words each court used about it, such as "erred" or "correctly found".
4. **Creates a report** (`report.html`) that opens in any web browser.

## What it never does

- It never says which court was right.
- It never recommends a conclusion.
- It cannot see trial transcripts (the word-for-word record of what was said in court), so every witness summary is marked "not checked against the actual testimony".
- Every label shows the clue words that produced it, so anyone can check and question it.

## Results

- Tested on the three decisions in *Ewert v. Canada* (2015, 2016 and 2018). In this case, a prisoner challenged the risk tests used on Indigenous prisoners, and three courts reached different conclusions.
- **Sorted 239 of 280 paragraphs (85%).** The other 41 were left unsorted, mostly because they quoted a law or mixed several people's views in one paragraph.
- The clue words were adjusted using these three decisions, so the tool would likely sort fewer paragraphs in other cases.

## What I learned

- How to write rules that work on real-world text, which is often messy and inconsistent.
- How to design software that supports a person's judgment instead of replacing it.
- How to test a tool honestly: the program includes a 15-paragraph check where a person labels paragraphs first, then compares their labels with the tool's.

## Next steps

- Test it on many more court decisions, with legal professionals checking the labels.
- Test whether an AI model could label paragraphs more accurately while following the same rules.

## Try it yourself

### What you need

- **Python 3**, a free programming language. If you don't have it, download it from [python.org](https://www.python.org/downloads/). On Windows, tick **"Add Python to PATH"** during installation.
- Nothing else. JusticeLens only uses tools that come with Python.

### Steps

1. **Download this project.** Click the green **Code** button near the top of this page, choose **Download ZIP**, then unzip the folder.
2. **Add the court decisions.** The three decisions are not included here, so each user saves their own copy. The `decisions` folder has a short guide (`decisions/README.md`) that explains how.
3. **Open a terminal in the project folder.** A terminal is a window where you type commands.
   - **Windows:** open the folder, click the address bar at the top, type `cmd` and press **Enter**.
   - **Mac:** right-click the folder and choose **New Terminal at Folder**.
4. **Run the program** by typing this and pressing **Enter**:

   ```
   python justicelens.py
   ```

   On a Mac, you may need to type `python3` instead of `python`.

### Optional

To look at a different topic, add `--topic` and a word:

```
python justicelens.py --topic "Indigenous"
```

To check the sorting yourself, first create a test sheet, then score it:

```
python justicelens.py --make-test
python justicelens.py --test
```
## Sample output

Running `python justicelens.py` on the three *Ewert v. Canada* decisions prints:

```
Decision               Paragraphs     W     A     R  Not sorted
2015 FC 1093                  116    29     7    73           7
2016 FCA 203                   35     1     3    19          12
2018 SCC 30                   129     4    10    93          22
W = witness/expert summary   A = one side's argument   R = court's own reasoning
```

It also creates `report.html`, a web page showing each court's paragraphs side by side, and `justicelens.db`, a SQLite database with all the results.

## Results

- I tested JusticeLens on the three court decisions in *Ewert v. Canada* (2015, 2016 and 2018). In this case, a prisoner challenged the risk tests used on Indigenous prisoners, and three courts came to different conclusions.
- **It sorted 239 of 280 paragraphs (85%).** For the other 41, the clue words were not clear enough, so the tool left them unsorted instead of guessing.

## Limitations

- **It has only been tested on one case.** I adjusted the clue words using these three decisions, so it would probably sort fewer paragraphs in other cases.
- **It can make mistakes.** The tool looks for clue words. It does not understand what a paragraph means, so unusual wording can lead to the wrong label.
- **Its accuracy has not been checked by experts yet.** The 15-paragraph check compares the tool with one person's labels, not with trained legal professionals.
- **It only reads published decisions.** It cannot see trial transcripts (the word-for-word record of what was said in court), so it cannot check whether a judge described a witness accurately.
- **It only finds certain kinds of references.** It finds references written like "paragraph 82", but may miss ones written another way.
- **Setup is done by hand.** Each decision has to be copied and saved manually, and it only works with English decisions that have numbered paragraphs.

## Future plans

1. **Test it on more cases:** at least 20 decisions from different courts and areas of law.
2. **Check its accuracy properly:** ask law students or legal professionals to label 100 or more paragraphs, then compare their labels with the tool's.
3. **Compare simple rules with AI:** test whether an AI model can label paragraphs more accurately while following the same rules: show the sources, and never recommend a conclusion.
4. **Make it easier to use:** load decisions automatically where the website allows it, support French decisions, and add a simple web page so people don't need to use the terminal.

## Built with

Python 3, using only its built-in tools.

## AI acknowledgement

Some parts of the code were written with help from Claude (Anthropic).

Author

Dishneet Gill, Bachelor of Science student (computational science), Capilano University. I built JusticeLens for my capstone course (CAPS 499) as a working demo for my research article on AI in the Canadian justice system.
