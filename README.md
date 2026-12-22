# JusticeLens

**Sorts the record. Does not decide.**

JusticeLens reads judges' published reasons for judgment. It splits each decision into its numbered paragraphs and sorts every paragraph into one of three kinds:

| Letter | Kind | Example clue words |
|---|---|---|
| **W** | The judge's summary of what a witness or expert said | testified, her evidence, cross-examination |
| **A** | One side's argument, with whose side it is | submits, argues, the appellant |
| **R** | The court's own reasoning | I find, in my view, we would |

If the clue words don't give a clear answer, the paragraph stays **Not sorted**.

It then does three things:

1. **Topic side by side.** Every paragraph on one topic is laid out with one column per court, so you can see how each court handled it in its own words.
2. **Read together.** Inside one decision, it places a witness or expert summary that uses reliability words (like "unreliable" or "not validated") next to the court's own reasoning on the same topic.

3. **Paragraph links.** Higher courts cite the exact paragraphs they review, for example "(reasons, at paragraph 82)". JusticeLens follows those numbers and links each one to the paragraph of the court below. It shows the words each court uses about it, such as "erred" or "correctly found", and points to the paragraphs that follow ("read on"). References to other cases are skipped.

There are also things it never does:

- It never says which court is right.
- It never writes a recommended conclusion.
- It never sees transcripts. Because of that, every witness or expert summary is marked **"Not checked against the actual testimony."**

Every label shows the clue words that produced it, so you can question it.

---

## 1. Set up (once)

1. Install **Python 3** from python.org. On Windows, tick **"Add Python to PATH"** during setup.
2. In VS Code, install the **Python** extension (made by Microsoft).
3. Unzip this folder. In VS Code, choose **File → Open Folder…** and pick `JusticeLens`.

You don't need to install anything else. JusticeLens uses only Python's built-in tools.

## 2. Add the three Ewert decisions

For each decision below:

1. Open the link and press **Ctrl+A**, then **Ctrl+C**.
2. In VS Code, right-click the `decisions` folder and choose **New File**.
3. Name the file exactly as shown, paste with **Ctrl+V**, and save.

| File name | Link |
|---|---|
| `2015_FC_1093.txt` | https://canlii.ca/t/gl9d9 |
| `2016_FCA_203.txt` | https://canlii.ca/t/gss4v |
| `2018_SCC_30.txt` | https://www.canlii.org/en/ca/scc/doc/2018/2018scc30/2018scc30.html |

You don't need to clean anything up. JusticeLens skips the page menus and headnote, starts at paragraph [1], and stops at "Solicitors for…".

## 3. Run it

```
python justicelens.py
```

The default topic is `burden|onus`. That's where the Federal Court and the Federal Court of Appeal split. The `|` means "or".

To try another topic:

```
python justicelens.py --topic "Aboriginal|Indigenous"
python justicelens.py --topic "PCL-R"
python justicelens.py --topic "cultural"
```

You can also change `TOPIC = ...` near the top of `justicelens.py` and press Run.

## 4. The 15-passage test (checks how well the sorting works)

1. Make the test sheet:

   ```
   python justicelens.py --make-test
   ```

   This picks 15 random paragraphs (5 from each decision) and saves them in `test_sheet.txt`. **It does not show JusticeLens's labels.**
2. Open `test_sheet.txt` and label every passage **yourself**. Type W, A, R or O after `MY LABEL:`, then save. Do this before you look at JusticeLens's labels, or its answers could anchor yours.
3. Score it:

   ```
   python justicelens.py --test
   ```

   This shows how many of the 15 JusticeLens matched, a table of where you agreed and disagreed, and each disagreement with its clue words. The results are also saved in `test_results.txt`.

## 5. Screenshot for Fig. 6

Run step 3, then take a screenshot of VS Code with the terminal output showing. You can also screenshot `report.html` in your browser.

---

## How the labels are made

Each kind of passage has clue words. A strong clue is worth 2 points and a weak clue is worth 1. The same words never count twice. The kind whose strong clue appears first in the paragraph gets 2 extra points, because a paragraph's opening words usually show what it is. The highest total wins.

- A **witness summary (W)** or an **argument (A)** needs at least one strong clue.
- If **no witness, side or earlier court is speaking**, the paragraph is labelled as the **court's own words (R)**, because a judgment is written in the court's voice.
- For **arguments**, the words just before the argument verb (such as "Mr. Ewert argues" or "The Crown submits") show **whose side** it is. The parties are read from the top of the decision.

A paragraph is **Not sorted** if:

- two kinds tie,
- it mostly **describes an earlier court's decision**, or
- it mostly **quotes a law**.

The clue lists are in `RULES` near the top of `justicelens.py`. You can read them and change them.

**Note:** the clue words were improved using the three Ewert decisions, so the 15-passage test may score higher on these decisions than it would on new ones.

AI Acknowledgement: Built for CAPS 499 at Capilano University with help from Claude in some parts of coding. 
