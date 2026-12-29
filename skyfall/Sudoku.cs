// A fixed 9x9 adapter. No keys, coordinates, general text insertion or submit.
using System;
using System.Drawing;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Automation;

static partial class BrowserNav
{
    static string Digest(string s)
    {
        using (var sha = SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(s))).Replace("-", "").ToLowerInvariant();
    }

    static bool PuzzlePage(string address)
    {
        if (address == null || address.Length > 12000) return false;
        if (Regex.IsMatch(address, @"\Ahttps://east\.websudoku\.com/(?:\?(?:level=[1-4](?:&set_id=[0-9]{1,14})?)?)?\z"))
            return true;

        // Offline sheets have a pinned, script-free template. Only cell digits vary.
        const string prefix = "data:text/html;base64,";
        if (!address.StartsWith(prefix, StringComparison.Ordinal)) return false;
        var bytes = Convert.FromBase64String(address.Substring(prefix.Length));
        if (prefix + Convert.ToBase64String(bytes) != address) return false;
        string html = new UTF8Encoding(false, true).GetString(bytes);
        string empty = Regex.Replace(html, "class=s0 readonly value=[1-9]", "class=d0 maxlength=1");
        return Digest(empty) == "fb53857ad9d3b32c85f5f45927f678c312cde7ab631c601deed02f445a954c94";
    }

    sealed class Grid
    {
        public int[] tableId;
        public Rectangle area;
        public AutomationElement[] cells = new AutomationElement[81];
        public string digits, identity;
    }

    static Grid ReadGrid(AutomationElement doc, string address)
    {
        Check();
        Require(Windows(true).Count == 0 && DocumentAddress(doc) == address);
        var tables = doc.FindAll(TreeScope.Descendants, new AndCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Table),
            new PropertyCondition(AutomationElement.AutomationIdProperty, "puzzle_grid")));
        Require(tables.Count == 1);
        var table = tables[0];
        Require(table.Current.ProcessId == pid && table.Current.ClassName == "t" &&
                !table.Current.IsOffscreen && !table.Current.IsPassword);
        // Exclude frames and embedded documents even when their controls mimic the board.
        var parent = table;
        for (int depth = 0; ; ++depth) {
            Require(depth < 16);
            parent = TreeWalker.ControlViewWalker.GetParent(parent);
            Require(parent != null && parent.Current.ProcessId == pid);
            if (parent.Current.ControlType == ControlType.Document) {
                Require(Automation.Compare(parent, doc));
                break;
            }
        }

        var cache = new CacheRequest();
        cache.Add(AutomationElement.AutomationIdProperty);
        cache.Add(AutomationElement.ClassNameProperty);
        cache.Add(AutomationElement.BoundingRectangleProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.IsEnabledProperty);
        cache.Add(ValuePattern.ValueProperty);
        cache.Add(ValuePattern.IsReadOnlyProperty);
        AutomationElementCollection edits;
        var safeEdits = new AndCondition(
            new PropertyCondition(AutomationElement.ProcessIdProperty, pid),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit),
            new PropertyCondition(AutomationElement.IsPasswordProperty, false));
        using (cache.Activate()) edits = table.FindAll(TreeScope.Descendants, safeEdits);
        Require(edits.Count == 81);
        var grid = new Grid();
        grid.tableId = table.GetRuntimeId();
        var digits = new char[81];
        var signature = new StringBuilder(address);
        using (var browser = System.Diagnostics.Process.GetProcessById(pid))
            signature.Append("|").Append(pid).Append("|").Append(root.ToInt64()).Append("|")
                .Append(browser.StartTime.ToUniversalTime().Ticks);
        foreach (var part in new[] {doc, table}) signature.Append("|" + String.Join(",", part.GetRuntimeId()));
        for (int i = 0; i < 81; ++i) {
            var field = edits[i];
            var info = field.Cached;
            int x = i % 9, y = i / 9;
            Require(!info.IsOffscreen && info.IsEnabled && info.AutomationId == "f" + x + y);
            var box = info.BoundingRectangle;
            Require(!box.IsEmpty && box.Width > 4 && box.Height > 4 && box.Width < 400 && box.Height < 400);
            var bounds = Rectangle.FromLTRB((int)Math.Floor(box.Left), (int)Math.Floor(box.Top),
                                           (int)Math.Ceiling(box.Right), (int)Math.Ceiling(box.Bottom));
            grid.area = i == 0 ? bounds : Rectangle.Union(grid.area, bounds);
            if (x > 0) Require(box.Left > grid.cells[i-1].Cached.BoundingRectangle.Left);
            if (y > 0) Require(box.Top > grid.cells[i-9].Cached.BoundingRectangle.Top);
            bool given = (bool)field.GetCachedPropertyValue(ValuePattern.IsReadOnlyProperty);
            string value = (string)field.GetCachedPropertyValue(ValuePattern.ValueProperty);
            Require(info.ClassName == (given ? "s0" : "d0"));
            Require((!given && value == "") || (value.Length == 1 && value[0] >= '1' && value[0] <= '9'));
            signature.Append(given ? "|g" : "|w").Append(String.Join(",", field.GetRuntimeId()));
            digits[i] = value.Length == 0 ? '0' : value[0];
            grid.cells[i] = field;
        }
        grid.digits = new string(digits);
        grid.identity = Digest(signature.ToString());
        Check();
        return grid;
    }

    static string CellText(char c) { return c == '0' ? "" : c.ToString(); }

    static string Reason(char kind)
    {
        switch (kind) {
            case 'X': return "Correct entry";
            case 'S': return "Only digit";
            case 'R': return "Only in row";
            case 'C': return "Only in column";
            case 'B': return "Only in box";
            case 'P': return "Naked pair";
            case 'L': return "Locked digit";
            case 'T': return "Naked triple";
            case 'W': return "X-Wing";
            case 'D': return "Contradiction";
            case 'Y': return "XY-chain";
            case 'U': return "Unique solution";
            default: throw new InvalidOperationException();
        }
    }

    static void ReportClues(Grid grid)
    {
        var clues = grid.digits.Select((digit, i) => grid.cells[i].Cached.ClassName == "s0" ? digit : '0');
        Console.WriteLine("clues " + new string(clues.ToArray()));
        Console.Out.Flush();
    }

    static bool SudokuPeers(int a, int b)
    {
        return a / 9 == b / 9 || a % 9 == b % 9 ||
               (a / 27 == b / 27 && a % 9 / 3 == b % 9 / 3);
    }

    static void TraceChain(AutomationElement doc, string address, Grid grid, string path, int target, string move)
    {
        var trail = Enumerable.Range(0, path.Length / 2).Select(n => Int32.Parse(path.Substring(2*n,2))).ToArray();
        Require(trail.Distinct().Count() == trail.Length);
        var labels = new string[trail.Length];
        bool contradiction = move[1] == 'D';
        var scratch = grid.digits.ToCharArray();
        if (contradiction) Require(trail[0] == target);
        for (int n = 0; n < trail.Length; ++n) {
            int i = trail[n];
            Require(i < 81 && grid.digits[i] == '0' && grid.cells[i].Cached.ClassName == "d0" &&
                    (contradiction || n == 0 || SudokuPeers(i, trail[n-1])));
            var choices = "123456789".Where(d => !Enumerable.Range(0,81).Any(
                j => SudokuPeers(i,j) && scratch[j] == d)).ToArray();
            if (contradiction) {
                // Replay the proof in memory only. The last cell must lose
                // every candidate under the opposite of the suggested digit.
                if (n == 0) {
                    Require(choices.Length == 2 && choices.Contains(move[0]));
                    scratch[i] = choices.Single(d => d != move[0]);
                    labels[n] = "Suppose " + scratch[i];
                } else if (n == trail.Length - 1) {
                    Require(choices.Length == 0);
                    labels[n] = "No digit fits";
                } else {
                    Require(choices.Length == 1);
                    scratch[i] = choices[0];
                    labels[n] = "This forces " + scratch[i];
                }
                continue;
            }
            Require(choices.Length == 2);
            labels[n] = "Link " + (n+1) + "/" + trail.Length + "  " + choices[0] + " or " + choices[1];
        }
        for (int n = 0; n < trail.Length; ++n) {
            Check();
            var visible = VisibleDocument();
            Require(visible != null && Automation.Compare(doc, visible));
            var current = ReadGrid(doc, address);
            Require(current.identity == grid.identity && current.digits == grid.digits);
            PointAt(current.cells[trail[n]], labels[n]);
            for (int tick = 0; tick < 14; ++tick) {
                Require(!cancel.WaitOne(50));
                Check();
            }
        }
    }

    // This terminal branch can only verify or point. A solve that cannot
    // proceed has already requested the fixed clues for this snapshot.
    static int InspectSudoku(AutomationElement doc, string address, Grid grid, bool planning)
    {
        if (!planning) ReportClues(grid);
        string request = Console.ReadLine();
        if (request == "stop") return 0;
        bool mark = request != "verify";
        bool clean = request == "checked" && !planning;
        if (mark && !clean) Require(Regex.IsMatch(request, @"\A(?:hint [0-9]{2} [1-9](?:[SRCBPLTWU]|[YD] (?:[0-9]{2}){3,6})|review [0-9]{2}|choice [0-9]{2} [1-9]{2})\z"));
        var fields = request.Split(' ');
        if (fields.Length == 4) TraceChain(doc, address, grid, fields[3], Int32.Parse(fields[1]), fields[2]);
        for (int pass = 0; pass < (mark ? 2 : 1); ++pass) {
            Check();
            var visible = VisibleDocument();
            Require(visible != null && Automation.Compare(doc, visible));
            var fresh = ReadGrid(doc, address);
            Require(fresh.identity == grid.identity && fresh.digits == grid.digits);
            if (!mark || pass != 0) continue;
            int hold;
            if (clean) {
                // Anchor a fixed, passive result at the bottom center of the grid.
                PointAt(fresh.cells[8 * 9 + 4], fresh.digits.Contains("0") ? "No mistakes found" : "Sudoku complete");
                hold = 1100;
            } else {
                int index = Int32.Parse(fields[1]);
                bool hint = request.StartsWith("hint ", StringComparison.Ordinal);
                bool choice = fields[0] == "choice";
                Require(index < 81 && fresh.cells[index].Cached.ClassName == "d0" &&
                        (choice || (fresh.digits[index] == '0') == hint));
                Check();
                string caption = "Check this cell";
                if (choice) {
                    Require(fields[2][0] != fields[2][1]);
                    caption = "Fixed clues allow " + fields[2][0] + " or " + fields[2][1];
                } else if (hint) {
                    string move = fields[2];
                    caption = "Try " + move[0] + " \u00b7 " + Reason(move[1]);
                }
                PointAt(fresh.cells[index], caption);
                hold = hint || choice ? 2300 : 850;
            }
            // Hold the read-only explanation. Keep checking the target and cancellation.
            long until = timer.ElapsedMilliseconds + hold;
            while (timer.ElapsedMilliseconds < until) {
                Require(!cancel.WaitOne(50));
                Check();
            }
        }
        Check();
        Console.WriteLine("verified");
        return 0;
    }

    static void SetDigit(AutomationElement doc, string address, Grid grid, int index, char digit, string caption,
                         IElements entries, Ink.BatchProgress progress)
    {
        Check();
        var cell = grid.cells[index];
        var pattern = (ValuePattern)cell.GetCurrentPattern(ValuePattern.Pattern);
        var writer = PassiveWriter(entries, index, cell);
        PointAt(cell, caption, progress);
        var c = cell.Current;
        Require(Windows(true).Count == 0 && DocumentAddress(doc) == address &&
                c.ProcessId == pid && c.IsEnabled && !c.IsOffscreen && !c.IsPassword &&
                c.ControlType == ControlType.Edit && c.ClassName == "d0" &&
                c.AutomationId == "f" + (index % 9) + (index / 9) &&
                !pattern.Current.IsReadOnly && pattern.Current.Value == CellText(grid.digits[index]));
        Check();
        string next = CellText(digit);
        writer.SetValue(next);
        long until = timer.ElapsedMilliseconds + 450;
        while (true) {
            Require(!cell.Current.IsPassword);
            string value = pattern.Current.Value;
            if (value == next) return;
            Require(value == CellText(grid.digits[index]) && timer.ElapsedMilliseconds < until);
            // On Stop, finish observing the already-issued write for safe undo.
            // Check() is mandatory again before any subsequent action.
            Thread.Sleep(10);
        }
    }

    static int Sudoku(int batch, string mode)
    {
        bool newSheet = mode == "sheet";
        int completed = 0;
        try {
            stage = "page";
            Check();
            Require(batch >= 1 && batch <= 16 && Windows(true).Count == 0);
            // A browser that has not seen an accessibility client yet may
            // publish the visible document shortly after the first query.
            string expectedSheet = newSheet ? Console.ReadLine() : null;
            if (newSheet) Require(Regex.IsMatch(expectedSheet, @"\A[a-f0-9]{64}\z"));
            AutomationElement doc;
            string address;
            while (true) {
                Check();
                doc = VisibleDocument();
                address = doc == null ? null : DocumentAddress(doc);
                if (address != null && (!newSheet || (address.Length <= 12000 &&
                    address.StartsWith("data:text/html;base64,", StringComparison.Ordinal) &&
                    Digest(address) == expectedSheet))) break;
                Require(timer.ElapsedMilliseconds < (newSheet ? 4500 : 1400) && !cancel.WaitOne(40));
            }
            Require(PuzzlePage(address));
            stage = "grid";
            Grid grid = ReadGrid(doc, address);
            // One private pipe. No board data in arguments, diagnostics or audit logs.
            Console.WriteLine("ready " + grid.identity + " " + grid.digits);
            Console.Out.Flush();
            string command = Console.ReadLine();
            if (command == null || command == "stop") return 0;
            stage = "changed";
            bool planning = command == "plan";
            if (planning) {
                Require(mode == "sudoku" || mode == "sheet");
                ReportClues(grid);
                command = Console.ReadLine();
                if (command == null || command == "stop") return 0;
            }
            if (command == "inspect") return InspectSudoku(doc, address, grid, planning);
            // Only a plan based on this grid's clue mask may fill empty cells.
            Require(planning == command.StartsWith("fill ", StringComparison.Ordinal));
            bool correct = command == "correct";
            bool repair = correct || command == "repair";
            Require(correct == (mode == "correct") && (command == "repair") == (mode == "repair"));
            if (repair) {
                ReportClues(grid);
                command = Console.ReadLine();
                if (command == null || command == "stop") return 0;
                if (correct) Require(Regex.IsMatch(command, @"\Akeep [1-9]{81} (?:[0-9]{2}X){1,81}\z"));
                else Require(Regex.IsMatch(command, @"\Amend [1-9]{81} (?:[0-9]{2}X)*(?:[0-9]{2}[SRCBPLTWYDU])*\z"));
            } else {
                Require(Regex.IsMatch(command, @"\A(?:fill [0-9]{81} (?:[0-9]{2}[SRCBPLTWYDU]){1,81}|(?:undo|back) [0-9]{81})\z"));
            }
            bool restore = command.StartsWith("back ", StringComparison.Ordinal);
            Require(restore == (mode == "restoregrid"));
            bool undo = restore || command.StartsWith("undo ", StringComparison.Ordinal);
            string target = command.Substring(5, 81);
            // Independently check the entire replacement grid before the first edit.
            if (repair) {
                for (int i = 0; i < 9; ++i) {
                    var positions = Enumerable.Range(0, 9);
                    Require(positions.Select(j => target[9*i+j]).Distinct().Count() == 9 &&
                            positions.Select(j => target[9*j+i]).Distinct().Count() == 9 &&
                            positions.Select(j => target[27*(i/3)+3*(i%3)+9*(j/3)+j%3]).Distinct().Count() == 9);
                }
            }
            // Validate the complete solution first. Correction-only permission
            // can never fill an empty cell, even with a malformed move list.
            if (correct)
                target = new string(target.Select((digit,i) => grid.digits[i] == '0' ? '0' : digit).ToArray());
            var changes = Enumerable.Range(0, 81).Where(i => grid.digits[i] != target[i]).ToArray();
            Require(changes.Length > 0);
            string[] reasons = new string[changes.Length];
            if (!undo) {
                var plan = command.Substring(87);
                Require(plan.Length == 3 * changes.Length);
                var order = new int[changes.Length];
                for (int i = 0; i < order.Length; ++i) {
                    order[i] = Int32.Parse(plan.Substring(3*i, 2));
                    Require(order[i] < 81 && (grid.digits[order[i]] != '0') == (plan[3*i+2] == 'X'));
                    reasons[i] = Reason(plan[3*i+2]);
                }
                Require(order.OrderBy(i => i).SequenceEqual(changes));
                changes = order;
            }
            foreach (int index in changes) {
                Require(grid.cells[index].Cached.ClassName == "d0");
                if (undo) Require(grid.digits[index] != '0' && (restore || target[index] == '0'));
            }
            var expected = grid.digits.ToCharArray();
            stage = "passive";
            var entries = PassiveEdits(grid);
            stage = "changed";
            while (true) {
                // Re-read the entire board between batches, including after the last move.
                Check();
                var visible = VisibleDocument();
                Require(visible != null && Automation.Compare(doc, visible));
                Grid current = ReadGrid(doc, address);
                Require(current.identity == grid.identity && current.digits == new string(expected));
                if (completed == changes.Length) break;
                if (completed > 0) {
                    Console.WriteLine("batch " + completed);
                    Console.Out.Flush();
                    Require(Console.ReadLine() == "continue");
                    Check();
                }
                int stop = Math.Min(completed + batch, changes.Length);
                while (completed < stop) {
                    int index = changes[completed];
                    string caption = (undo ? "Undo" : target[index] + " · " + reasons[completed]) +
                        "   " + (completed + 1) + "/" + changes.Length;
                    // Count only earlier writes already confirmed by UIA. The
                    // final board check still owns the success message.
                    var progress = changes.Length == 1 ? null : new Ink.BatchProgress {
                        WorkArea = current.area, Completed = completed, Total = changes.Length,
                        Title = undo ? "Undoing moves" : correct ? "Fixing entries" : "Solving Sudoku"
                    };
                    SetDigit(doc, address, current, index, target[index], caption, entries, progress);
                    expected[index] = target[index];
                    ++completed;
                }
            }
            Console.WriteLine("done " + completed);
            return 0;
        } catch (Exception) {
            Console.WriteLine(stage + " " + completed);
            return 1;
        }
    }
}
