// Internal destinations and document identity for the Windows browser helper.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Automation.Text;

static partial class BrowserNav
{
    sealed class Section {
        public readonly string name, path, row;
        public Section(string name, string path, string row = null) {
            this.name = name; this.path = path; this.row = row;
        }
    }

    static Dictionary<string, Section> Sections()
    {
        var rows = new Dictionary<string, Section> {
            {"appearance", new Section("Appearance", "appearance")},
            {"languages", new Section("Languages", "languages")},
            {"accessibility", new Section("Accessibility", "accessibility")},
            {"downloadprefs", new Section("Downloads", "downloads")},
            {"defaultbrowser", new Section("Default browser", "defaultBrowser")},
            {"privacy", new Section(edge ? "Privacy, search, and services" : "Privacy and security", "privacy")},
            {"startup", new Section(edge ? "Start, home, and new tab page" : "On startup", edge ? "startHomeNTP" : "onStartup")},
            {"system", new Section(edge ? "System and performance" : "System", "system")}
        };
        if (!edge) {
            rows.Add("siteprefs", new Section("Site settings","content","siteSettingsLinkRow"));
            rows.Add("cameraprefs", new Section("Camera","content/camera","media-stream-camera"));
            rows.Add("micprefs", new Section("Microphone","content/microphone","media-stream-mic"));
            rows.Add("locationprefs", new Section("Location","content/location","location"));
            rows.Add("notificationprefs", new Section("Notifications","content/notifications","notifications"));
            rows.Add("jsprefs", new Section("JavaScript","content/javascript","javascript"));
            rows.Add("imageprefs", new Section("Images","content/images","images"));
            rows.Add("popupprefs", new Section("Pop-ups and redirects","content/popups","popups"));
            rows.Add("performance", new Section("Performance", "performance"));
            rows.Add("search", new Section("Search engine", "search"));
            rows.Add("engines", new Section("Manage search engines and site search", "searchEngines", "enginesSubpageTrigger"));
            rows.Add("fonts", new Section("Customize fonts", "fonts", "customize-fonts-subpage-trigger"));
        }
        return rows;
    }

    static string Address(string page)
    {
        string scheme = edge ? "edge://" : "chrome://";
        if (edge && page == "history") return "edge://history/all";
        if (edge && page == "favorites") return "edge://favorites/";
        if (page == "extensions" || page == "downloads" || (!edge && (page == "bookmarks" || page == "history"))) return scheme + page + "/";
        return scheme + "settings/" + (page == "settings" ? (edge ? "profiles" : "") : Sections()[page].path);
    }

    // This is a native document ValuePattern comparison. Never use a page
    // title, HTML text, or the editable address bar to authorize an action.
    static string DocumentAddress(AutomationElement doc)
    {
        object pattern;
        if (doc.Current.ControlType != ControlType.Document || doc.Current.ProcessId != pid ||
            doc.Current.IsOffscreen || doc.Current.IsPassword ||
            !doc.TryGetCurrentPattern(ValuePattern.Pattern, out pattern)) return null;
        return ((ValuePattern)pattern).Current.Value;
    }

    static AutomationElement[] Children(AutomationElement parent)
    {
        var cache = new CacheRequest();
        cache.Add(AutomationElement.ProcessIdProperty);
        cache.Add(AutomationElement.ControlTypeProperty);
        cache.Add(AutomationElement.IsPasswordProperty);
        cache.Add(AutomationElement.IsOffscreenProperty);
        cache.Add(AutomationElement.IsEnabledProperty);
        cache.Add(AutomationElement.ClassNameProperty);
        using (cache.Activate())
            return parent.FindAll(TreeScope.Children, Automation.ControlViewCondition).Cast<AutomationElement>().ToArray();
    }

    static AutomationElement VisibleDocument(AutomationElement start = null, bool internalCheck = false)
    {
        var queue = new Queue<AutomationElement>();
        var window = start ?? AutomationElement.FromHandle(root);
        queue.Enqueue(window);
        int limit = 350;
        AutomationElement found = null, detached = null;
        while (queue.Count != 0) {
            Check();
            var parent = queue.Dequeue();
            foreach (AutomationElement node in Children(parent)) {
                Require(--limit > 0);
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword || c.IsOffscreen) continue;
                var type = c.ControlType;
                if (type == ControlType.Document) {
                    if (internalCheck && !edge && parent == window) {
                        if (detached != null) return null;
                        detached = node;
                        continue;
                    }
                if (found != null) return null;
                    found = node;
                } else if (type == ControlType.Pane || type == ControlType.Custom ||
                           type == ControlType.Group || type == ControlType.Window) queue.Enqueue(node);
            }
        }
        if (detached == null || found == null) return found;
        // Chrome can retain the old internal document as a direct child of
        // the HWND when reactivating a tab. For read-only page verification
        // require a single document under the native browser frame and a
        // matching selected tab. Never choose between two mounted documents.
        var address = DocumentAddress(detached);
        if (address != Address("downloads") && address != Address("extensions") && address != Address("bookmarks") &&
            address != Address("history") &&
            CurrentSettings(detached) == null) return null;
        var mounted = VisibleDocument(BrowserView());
        if (mounted == null || !Automation.Compare(mounted, found) || Automation.Compare(detached, found))
            return null;
        var strip = ReadStrip();
        if (WithoutMemoryUsage(strip.labels[strip.selected]) != mounted.Current.Name ||
            Windows(true).Count != 0) return null;
        return mounted;
    }

    // Search a bounded prefix of static text in reading order. Do not request
    // names or values, or traverse forms, nested documents or editable text.
    static TextPatternRange TextHit(AutomationElement node, string phrase, ref int remaining,
                                    string after = null)
    {
        object pattern;
        var c = node.Current;
        if (c.ProcessId != pid || c.ControlType != ControlType.Text || c.IsPassword ||
            !node.TryGetCurrentPattern(TextPattern.Pattern, out pattern)) return null;
        var range = ((TextPattern)pattern).DocumentRange;
        if (!Object.Equals(range.GetAttributeValue(TextPattern.IsReadOnlyAttribute), true)) return null;
        // Advance within this read-only node, without reading the surrounding
        // page text. Providers must advance past the full previous match.
        while (remaining > 0) {
            Check();
            var hit = range.FindText(after ?? phrase, false, true);
            if (hit == null) return null;
            const TextPatternRangeEndpoint start = TextPatternRangeEndpoint.Start;
            const TextPatternRangeEndpoint end = TextPatternRangeEndpoint.End;
            Require(hit.CompareEndpoints(start, range, start) >= 0 &&
                    hit.CompareEndpoints(end, range, end) <= 0 && hit.CompareEndpoints(end, hit, start) > 0);
            // In the anchor node, start counting at the end of the anchor.
            if (after != null) after = null;
            else if (--remaining == 0) return hit;
            range.MoveEndpointByRange(start, hit, end);
            Require(range.CompareEndpoints(start, hit, end) == 0);
            if (range.CompareEndpoints(start, range, end) == 0) break;
        }
        return null;
    }

    sealed class SearchLimit : Exception { }
    sealed class DuplicateHeading : Exception { }

    // Chromium headings can be Text controls without their own TextPattern.
    // Scope the document range to this child and exclude rich edit content.
    static TextPatternRange HeadingHit(AutomationElement doc, AutomationElement node, string[] labels,
                                       out string phrase)
    {
        phrase = null;
        var c = node.Current;
        if (c.ProcessId != pid || c.IsPassword || !c.IsEnabled ||
            (c.ControlType != ControlType.Text && c.ControlType != ControlType.Group)) return null;
        var range = ((TextPattern)doc.GetCurrentPattern(TextPattern.Pattern)).RangeFromChild(node);
        if (range == null || !Object.Equals(range.GetAttributeValue(TextPattern.IsReadOnlyAttribute), true)) return null;
        string name = node.Current.Name;
        phrase = labels.FirstOrDefault(x => String.Equals(x, name, StringComparison.OrdinalIgnoreCase));
        return phrase == null ? null : range.FindText(phrase, false, true);
    }

    static bool StaticHeading(AutomationElement doc, AutomationElement node)
    {
        for (int depth = 0; depth < 48; ++depth) {
            Check();
            node = TreeWalker.ControlViewWalker.GetParent(node);
            if (node == null) return false;
            if (Automation.Compare(node, doc)) return true;
            var c = node.Current;
            if (c.ProcessId != pid || c.IsPassword || !c.IsEnabled) return false;
            var t = c.ControlType;
            if (t != ControlType.Group && t != ControlType.Pane &&
                t != ControlType.List && t != ControlType.ListItem) return false;
        }
        return false;
    }

    // Match the heading level and complete accessible name in the provider.
    // Resolve only the resulting identities in the same mounted document.
    static AutomationElement FindHeading(AutomationElement doc, string[] labels, string parent,
                                         out string matched, out AutomationElement section,
                                         HashSet<string> body = null)
    {
        matched = null;
        section = null;
        const int headingLevel = 30173, first = 80051, last = 80059, ignoreCase = 1;
        var api = PassiveClient();
        var id = api.CreatePropertyCondition(AutomationElement.RuntimeIdProperty.Id, doc.GetRuntimeId());
        var matches = api.ElementFromHandle(root).FindAll((int)TreeScope.Descendants, id);
        Require(matches.Length() == 1);
        var mounted = matches.GetElement(0);
        Require(mounted.GetRuntimeId().SequenceEqual(doc.GetRuntimeId()));
        var levels = api.CreatePropertyCondition(headingLevel, first);
        for (int level = first + 1; level <= last; ++level)
            levels = api.CreateOrCondition(levels, api.CreatePropertyCondition(headingLevel, level));
        var label = api.CreatePropertyConditionEx(AutomationElement.NameProperty.Id, labels[0], ignoreCase);
        for (int i = 1; i < labels.Length; ++i)
            label = api.CreateOrCondition(label,
                api.CreatePropertyConditionEx(AutomationElement.NameProperty.Id, labels[i], ignoreCase));
        if (parent != null)
            label = api.CreateOrCondition(label,
                api.CreatePropertyConditionEx(AutomationElement.NameProperty.Id, parent, ignoreCase));
        var safe = api.CreatePropertyCondition(AutomationElement.IsPasswordProperty.Id, false);
        Check();
        var list = mounted.FindAll((int)TreeScope.Descendants,
            api.CreateAndCondition(levels, api.CreateAndCondition(safe, label)));
        int count = list.Length();
        if (count > 16) throw new SearchLimit();
        // For a scoped search only, walk the outline in document order.
        // Unrelated headings contribute levels and identities, never text.
        var candidates = new HashSet<string>();
        if (parent != null) {
            for (int i = 0; i < count; ++i)
                candidates.Add(String.Join(",", list.GetElement(i).GetRuntimeId()));
            list = mounted.FindAll((int)TreeScope.Descendants, levels);
            count = list.Length();
            if (count > 128) throw new SearchLimit();
        }
        int activeLevel = 0;
        AutomationElement active = null;
        AutomationElement match = null;
        for (int i = 0; i < count; ++i) {
            Check();
            var entry = list.GetElement(i);
            var key = entry.GetRuntimeId();
            int level = 0;
            if (parent != null) {
                level = (int)entry.GetCurrentPropertyValue(headingLevel);
                Require(level >= first && level <= last);
                if (level <= activeLevel) active = null;
                if (!candidates.Contains(String.Join(",", key))) continue;
            }
            var filter = new PropertyCondition(AutomationElement.RuntimeIdProperty, key);
            var node = doc.FindFirst(TreeScope.Descendants, filter);
            Require(node != null && node.GetRuntimeId().SequenceEqual(key));
            string phrase;
            if (!StaticHeading(doc, node)) continue;
            if (parent != null && HeadingHit(doc, node, new[] {parent}, out phrase) != null) {
                active = node;
                activeLevel = level;
                continue;
            }
            if (parent != null && active == null) continue;
            if (HeadingHit(doc, node, labels, out phrase) == null) continue;
            if (match != null) throw new DuplicateHeading();
            match = node;
            section = active;
            matched = phrase;
        }
        if (match != null && body != null) {
            // Intersect the ordinary read-only text walk with this outline interval.
            // Even a heading in a subtree skipped by that walk ends the interval.
            var text = api.CreatePropertyCondition(AutomationElement.ControlTypeProperty.Id, ControlType.Text.Id);
            var outline = mounted.FindAll((int)TreeScope.Descendants, api.CreateOrCondition(levels, text));
            int size = outline.Length();
            if (size > 650) throw new SearchLimit();
            string start = RuntimeKey(match);
            int depth = 0;
            for (int i = 0; i < size; ++i) {
                Check();
                var entry = outline.GetElement(i);
                string key = String.Join(",", entry.GetRuntimeId());
                if (depth == 0 && key != start) continue;
                int level = (int)entry.GetCurrentPropertyValue(headingLevel);
                if (key == start) {
                    Require(depth == 0 && level >= first && level <= last);
                    depth = level;
                } else if (level >= first && level <= last) {
                    if (level <= depth) break;
                } else body.Add(key);
            }
            Require(depth != 0);
        }
        return match;
    }

    static AutomationElement FindOccurrence(AutomationElement doc, string phrase, int remaining,
                                            string after, out AutomationElement anchor, out int local, out int position,
                                            string[] within, string parent)
    {
        anchor = null;
        local = 0;
        // A last match is valid only after a complete bounded traversal.
        // TextHit consumes non-overlapping hits, including repeated phrases
        // in one text node. Abort on the 65th rather than returning a prefix.
        position = remaining;
        HashSet<string> body = null;
        if (within != null) {
            body = new HashSet<string>();
            string name;
            AutomationElement unused;
            anchor = FindHeading(doc, within, parent, out name, out unused, body);
            if (anchor == null) return null;
        }
        bool last = remaining == -1;
        AutomationElement candidate = null;
        if (last) remaining = 65;
        var pending = new Stack<AutomationElement>();
        pending.Push(doc);
        int budget = 650;
        while (pending.Count != 0) {
            Check();
            var item = pending.Pop();
            if (item != doc && item.Cached.ControlType == ControlType.Text) {
                if (body != null && !body.Contains(RuntimeKey(item))) continue;
                if (after != null && anchor == null) {
                    int first = 1;
                    if (TextHit(item, after, ref first) == null) continue;
                    anchor = item;
                }
                int index = remaining;
                if (TextHit(item, phrase, ref remaining, item == anchor ? after : null) != null) {
                    if (last) throw new SearchLimit();
                    local = index;
                    return item;
                }
                if (last && remaining < index) {
                    local = index - remaining;
                    candidate = item;
                }
                continue;
            }
            var children = Children(item);
            if ((budget -= children.Length) < 0) {
                if (last || body != null) throw new SearchLimit();
                break;
            }
            for (int i = children.Length - 1; i >= 0; --i) {
                var c = children[i].Cached;
                if (c.ProcessId != pid || c.IsPassword) continue;
                var t = c.ControlType;
                if (t == ControlType.Group || t == ControlType.Pane || t == ControlType.Text ||
                    t == ControlType.List || t == ControlType.ListItem || t == ControlType.Hyperlink)
                    pending.Push(children[i]);
            }
        }
        if (last) position = 65 - remaining;
        return candidate;
    }

    static string SearchPhrase(string encoded)
    {
        Require(encoded.Length >= 4 && encoded.Length <= 88);
        var bytes = Convert.FromBase64String(encoded);
        var phrase = System.Text.Encoding.ASCII.GetString(bytes);
        Require(Convert.ToBase64String(bytes) == encoded &&
                System.Text.RegularExpressions.Regex.IsMatch(phrase, @"\A[A-Za-z][A-Za-z -]{1,62}[A-Za-z]\z"));
        return phrase;
    }

    static string LocateText(TabView selected)
    {
        var line = Console.ReadLine();
        string previousPage = null;
        if (line != null && line.StartsWith("R ", StringComparison.Ordinal)) {
            Require(selected == null && line.Length >= 73 && line.Length <= 417 && line[66] == ' ');
            previousPage = line.Substring(2, 64);
            Require(System.Text.RegularExpressions.Regex.IsMatch(previousPage, @"\A[a-f0-9]{64}\z"));
            line = line.Substring(67);
        }
        bool nestedText = line != null && line.StartsWith("V ", StringComparison.Ordinal);
        bool inferredText = nestedText || (line != null && line.StartsWith("T ", StringComparison.Ordinal));
        bool scopedText = inferredText || (line != null && line.StartsWith("S ", StringComparison.Ordinal));
        if (scopedText) line = line.Substring(2);
        Require(line != null && line.Length >= 6 &&
                line.Length <= (inferredText ? 508 : line[0] == 'U' ? 350 : line[0] == 'M' ? 261 : 247) && line[1] == ' ');
        bool follow = line[0] == 'N' || line[0] == 'P';
        bool topic = line[0] == 'M' || line[0] == 'U';
        bool heading = line[0] == 'H' || topic;
        var fields = line.Substring(2).Split(' ');
        string parent = null;
        if (nestedText || line[0] == 'U' || (line[0] == 'H' && fields.Length == 2)) {
            Require(fields.Length >= 2);
            parent = SearchPhrase(fields.Last());
            fields = fields.Take(fields.Length - 1).ToArray();
        }
        Require(previousPage == null || (parent != null && heading));
        int offset = follow ? 2 : 0;
        if (scopedText)
            Require(!heading && fields.Length >= offset + 2 && fields.Length <= offset + (inferredText ? 5 : 2));
        else Require(topic ? fields.Length <= 4 : fields.Length == offset + 1 || fields.Length == offset + 2);
        int prior = 0, ordinal;
        if (follow) {
            Require(selected == null && Int32.TryParse(fields[0], out prior) && prior >= 1 && prior <= 64 &&
                    System.Text.RegularExpressions.Regex.IsMatch(fields[1], @"\A[a-f0-9]{64}\z"));
            ordinal = prior + (line[0] == 'N' ? 1 : -1);
            Require(ordinal >= 1 && ordinal <= 64);
        } else if (heading) {
            Require(topic || fields.Length == 1);
            ordinal = 1;
        } else {
            Require(line[0] == 'L' || (line[0] >= '1' && line[0] <= '5'));
            ordinal = line[0] == 'L' ? -1 : line[0] - '0';
        }
        var labels = heading ? fields.Select(SearchPhrase).ToArray() : null;
        var within = scopedText ? fields.Skip(offset + 1).Select(SearchPhrase).ToArray() : null;
        var inferred = topic ? labels : inferredText ? within : null;
        if (inferred != null) Require(inferred.Distinct(StringComparer.OrdinalIgnoreCase).Count() == inferred.Length &&
            inferred.All(x => x.Length <= 48 && System.Text.RegularExpressions.Regex.IsMatch(x, @"\A[a-z]+(?:[ -][a-z]+){0,4}\z")));
        string phrase = heading ? labels[0] : SearchPhrase(fields[offset]);
        string after = !heading && !scopedText && fields.Length == offset + 2 ? SearchPhrase(fields[offset + 1]) : null;
        Check();
        string title = Title(root);
        Require(title.Length > 0 && !System.Text.RegularExpressions.Regex.IsMatch(title,
                "InPrivate|Incognito|Guest", System.Text.RegularExpressions.RegexOptions.IgnoreCase));
        Require(Windows(true).Count == 0);
        AutomationElement doc = null;
        // A newly selected page can have an empty placeholder document.
        // Wait for a mounted document without ever repeating a tab switch.
        if (!DestinationWait.Confirm(cancel, 1800, Check, () => {
            doc = VisibleDocument();
            return doc != null && (selected == null || doc.Current.Name == selected.labels[selected.selected]) &&
                   !String.IsNullOrEmpty(DocumentAddress(doc));
        })) return "unavailable";
        Action verifyTab = () => {
            if (selected == null) return;
            var live = ReadStrip();
            int index = selected.selected;
            Require(live.order == selected.order && live.selected == index &&
                    live.labels[index] == selected.labels[index] && doc.Current.Name == selected.labels[index]);
        };
        verifyTab();
        string address = DocumentAddress(doc);
        Uri uri;
        Require(Uri.TryCreate(address, UriKind.Absolute, out uri) && uri.UserInfo == "" &&
                (uri.Scheme == "https" || uri.Scheme == "http" || (uri.IsFile && !uri.IsUnc)));
        // Bind a continuation to this mounted document and the previous
        // occurrence. Only a digest leaves the helper, never the URL or title.
        string page = Digest(pid + "|" + root + "|" + RuntimeKey(doc) + "|" + Digest(title) + "|" +
                             Digest(address) + "|" + Digest(phrase) + "|" +
                             Digest(within == null ? after ?? "" : "S:" + String.Join("|", within) + ":" + parent));
        if (previousPage != null && previousPage != page) return "stale";
        Func<AutomationElement, AutomationElement, int, int, string> stamp = (node, reference, index, number) =>
            Digest(page + "|" + RuntimeKey(node) + "|" + (reference == null ? "" : RuntimeKey(reference)) +
                   "|" + index + "|" + number);
        Func<bool> samePrior = () => {
            if (!follow) return true;
            int index, number;
            AutomationElement reference;
            var previous = FindOccurrence(doc, phrase, prior, after, out reference, out index, out number, within, parent);
            return previous != null && stamp(previous, reference, index, number) == fields[1];
        };
        try { if (!samePrior()) return "stale"; }
        catch (DuplicateHeading) { return "stale"; }
        int local = 1, position = 1;
        AutomationElement anchor = null;
        AutomationElement item, section = null;
        if (heading) {
            try { item = FindHeading(doc, labels, parent, out phrase, out section); }
            catch (DuplicateHeading) { return "ambiguous " + page; }
        } else {
            try { item = FindOccurrence(doc, phrase, ordinal, after, out anchor, out local, out position, within, parent); }
            catch (DuplicateHeading) { return "ambiguous"; }
        }
        string prefix = anchor != null && anchor == item ? after : null;
        Action verify = () => {
            Check();
            var current = VisibleDocument();
            Require(current != null && Automation.Compare(current, doc) && DocumentAddress(current) == address &&
                    Title(root) == title && Windows(true).Count == 0);
        };
        verify();
        if (item == null) return "missing";
        Action verifyOrder = () => {
            verifyTab();
            if (heading) {
                string matched;
                AutomationElement currentSection;
                var label = FindHeading(doc, labels, parent, out matched, out currentSection);
                if (parent != null) Require(currentSection != null && Automation.Compare(currentSection, section));
                Require(label != null && Automation.Compare(label, item) && matched == phrase);
                verify();
                return;
            }
            Require(samePrior());
            if (!follow && ordinal == 1 && after == null && within == null) return;
            int currentIndex, currentPosition;
            AutomationElement fresh;
            var current = FindOccurrence(doc, phrase, ordinal, after, out fresh, out currentIndex, out currentPosition, within, parent);
            Require(currentPosition == position);
            if (after != null || within != null) Require(fresh != null && Automation.Compare(fresh, anchor));
            Require(current != null && Automation.Compare(item, current) && currentIndex == local);
        };
        Func<TextPatternRange> currentHit = () => {
            if (heading) {
                string matched;
                var range = HeadingHit(doc, item, labels, out matched);
                return matched == phrase ? range : null;
            }
            int index = local;
            return TextHit(item, phrase, ref index, prefix);
        };
        bool scroll = item.Current.IsOffscreen;
        if (scroll) {
            var move = (ScrollItemPattern)item.GetCurrentPattern(ScrollItemPattern.Pattern);
            Console.WriteLine("ready");
            Console.Out.Flush();
            Require(Console.ReadLine() == "scroll");
            verify();
            verifyOrder();
            Require(currentHit() != null && item.Current.IsOffscreen);
            Check();
            stage = "scroll";
            move.ScrollIntoView();
        }
        Func<System.Windows.Rect> bounds = () => {
            var hit = currentHit();
            if (hit != null && !item.Current.IsOffscreen)
                foreach (var r in hit.GetBoundingRectangles())
                    if (r.Width >= 2 && r.Width <= 3000 && r.Height >= 5 && r.Height <= 180 &&
                        doc.Current.BoundingRectangle.Contains(r)) return r;
            return System.Windows.Rect.Empty;
        };
        // A scroll can expose a range before its final layout. Wait for stable
        // geometry without scrolling again or switching to a different target.
        var match = System.Windows.Rect.Empty;
        var stable = System.Diagnostics.Stopwatch.StartNew();
        if (!DestinationWait.Confirm(cancel, 1300, verify, () => {
            var next = bounds();
            if (next != match) {
                match = next;
                stable.Restart();
            }
            return !match.IsEmpty && (!scroll || stable.ElapsedMilliseconds >= 100);
        })) return "changed";
        verifyOrder();
        Require(!match.IsEmpty && bounds() == match);
        var box = System.Drawing.Rectangle.Ceiling(new System.Drawing.RectangleF(
            (float)match.X, (float)match.Y, (float)match.Width, (float)match.Height));
        var screen = System.Windows.Forms.Screen.FromRectangle(box).Bounds;
        Require(screen.Contains(box));
        var mark = Ink.ForControl("pen", box, screen, topic ? "Possible match" : heading ? "Section" :
            ordinal == -1 ? "Last match" : ordinal == 1 ? "Text found" : "Match " + ordinal);
        float scale = Math.Min(2f, Math.Max(1f, GetDpiForWindow(root) / 96f));
        // Keep the underline only while the same range is in the same place.
        var frame = InkLayer.DrawingBounds(mark, screen, scale);
        double duration = mark.MotionMs * Ink.DurationScale(Environment.GetEnvironmentVariable("OCU_GUIDE_MOTION"));
        using (var surface = new InkLayer.CursorSurface())
        using (var frames = new NavigationPointer.FrameTimer(cancel, null, duration > 0))
        using (var layer = new InkLayer(frame)) {
            var clock = System.Diagnostics.Stopwatch.StartNew();
            long next = 0;
            bool shown = false, complete = false;
            do {
                Check();
                if (clock.ElapsedMilliseconds >= next) {
                    verify();
                    Require(bounds() == match);
                    next = clock.ElapsedMilliseconds + 110;
                }
                double at = clock.Elapsed.TotalMilliseconds;
                if (!complete) {
                    var progress = duration == 0 ? 1 : Math.Min(1, at / duration);
                    surface.Render(layer, frame, g => mark.Paint(g, frame, scale, progress));
                    if (!shown) layer.ShowPassive();
                    shown = true;
                    complete = progress >= 1;
                }
                System.Windows.Forms.Application.DoEvents();
                // Account for UIA and paint cost. Avoid adding a full sleep
                // to every frame or replaying missed ticks after a slow read.
                double now = clock.Elapsed.TotalMilliseconds;
                if (now >= duration + 950) break;
                double due = Math.Min(duration, NavigationPointer.NextFrame(at, 1000.0 / 120));
                if (frames.Wait(complete ? 16 : Math.Max(0, due - now), !complete) == 0) break;
            } while (true);
        }
        verify();
        verifyOrder();
        Require(bounds() == match);
        if (heading) return scroll ? "opened" : "present";
        return (scroll ? "opened " : "present ") + position + " " + stamp(item, anchor, local, position);
    }

    static bool AtPage(string page)
    {
        if (Windows(true).Count != 0) return false;
        try {
            var doc = VisibleDocument(internalCheck: true);
            if (doc == null || DocumentAddress(doc) != Address(page)) return false;
            // Chrome changes the document address before it has finished
            // replacing the previous page and closing the navigation drawer.
            return edge || !Sections().ContainsKey(page) ||
                doc.Current.Name == "Settings - " + Sections()[page].name;
        } catch (ElementNotAvailableException) { return false; }
    }

    static string CurrentSettings(AutomationElement doc)
    {
        string address = DocumentAddress(doc);
        if (address == Address("settings")) return "settings";
        foreach (var key in Sections().Keys)
            if (address == Address(key)) return key;
        return null;
    }

    static bool MenuControl(AutomationElement node, ControlType type, string label)
    {
        var c = node.Current;
        return c.ProcessId == pid && !c.IsPassword && c.IsEnabled && !c.IsOffscreen &&
            c.ControlType == type && c.Name == label;
    }

    static AutomationElement PanelControl(AutomationElement doc, Section section, bool expanded, out bool opener)
    {
        opener = false;
        var queue = new Queue<AutomationElement>();
        queue.Enqueue(doc);
        AutomationElement match = null;
        int budget = 320;
        while (queue.Count != 0) {
            Check();
            var container = queue.Dequeue();
            var controls = Children(container);
            budget -= controls.Length;
            Require(budget >= 0);
            var role = edge ? ControlType.RadioButton : ControlType.MenuItem;
            bool navigation = controls.Any(n => n.Cached.ControlType == role)
                && container.Current.ControlType == (edge ? ControlType.Group : ControlType.Menu)
                && controls.Any(n => n.Cached.ControlType == role && MenuControl(n, role, "Appearance"))
                && controls.Any(n => n.Cached.ControlType == role && MenuControl(n, role, "Default browser"));
            foreach (var node in controls) {
                var c = node.Cached;
                if (c.ProcessId != pid || c.IsPassword || c.IsOffscreen || !c.IsEnabled) continue;
                var type = c.ControlType;
                if (type == ControlType.Group || type == ControlType.Window || type == ControlType.Menu ||
                    type == ControlType.Pane || type == ControlType.ToolBar) queue.Enqueue(node);
                if (!expanded && type == ControlType.Button && MenuControl(node, type, edge ? "Settings menu" : "Main menu")) {
                    opener = true;
                    return node;
                } else if (navigation && type == role && MenuControl(node, role, section.name) &&
                           (edge || c.ClassName == "cr-nav-menu-item")) {
                    Require(match == null);
                    match = node;
                    opener = false;
                }
            }
            if (navigation) return match;
        }
        return match;
    }

    static void Follow(AutomationElement doc, string origin, AutomationElement node, Section section, bool opener)
    {
        bool expand = opener && edge;
        object pattern = node.GetCurrentPattern(expand ? ExpandCollapsePattern.Pattern : InvokePattern.Pattern);
        if (expand) Require(((ExpandCollapsePattern)pattern).Current.ExpandCollapseState == ExpandCollapseState.Collapsed);
        var passive = !edge ? DefaultAction(node) : null;
        PointAt(node, opener ? "Settings menu" : section.name);
        Require(Windows(true).Count == 0 && DocumentAddress(doc) == Address(origin) &&
            MenuControl(node, opener ? ControlType.Button : edge ? ControlType.RadioButton : ControlType.MenuItem,
                        opener ? (edge ? "Settings menu" : "Main menu") : section.name));
        Check();
        if (passive != null) passive.DoDefaultAction();
        else if (expand) ((ExpandCollapsePattern)pattern).Expand();
        else ((InvokePattern)pattern).Invoke();
    }

    // Only allow direct navigation links under Chrome's internal Settings
    // main group. Never descend into site lists, device pickers or switches.
    static AutomationElement SettingsLink(AutomationElement doc, Section section, string backFrom, bool allowHidden = false)
    {
        var main = Children(doc).SingleOrDefault(n => UsableGroup(n) && n.Current.AutomationId == "main");
        if (main == null) return null;
        var rows = Children(main);
        Require(rows.Length <= 160);
        if (backFrom != null)
            return rows.SingleOrDefault(n => n.Cached.ControlType == ControlType.Button &&
                !n.Cached.IsPassword && n.Cached.ProcessId == pid && n.Cached.IsEnabled && !n.Cached.IsOffscreen &&
                n.Current.ClassName == "icon-arrow-back" && n.Current.AutomationId == "closeButton" &&
                n.Current.Name == backFrom + " subpage back button");
        var row = rows.SingleOrDefault(n => n.Cached.ControlType == ControlType.Group &&
            n.Cached.ProcessId == pid && !n.Cached.IsPassword && n.Cached.IsEnabled &&
            n.Current.AutomationId == section.row);
        if (row == null) return null;
        var link = Children(row).SingleOrDefault(n => n.Cached.ControlType == ControlType.Hyperlink &&
            n.Cached.ProcessId == pid && !n.Cached.IsPassword && n.Cached.IsEnabled &&
            n.Current.AutomationId == "icon");
        if (link == null || (!allowHidden && (row.Cached.IsOffscreen || link.Cached.IsOffscreen))) return null;
        string label = link.Current.Name;
        Require(label == section.name || label.StartsWith(section.name + " ",StringComparison.Ordinal));
        return link;
    }

    // Read only the fixed default choices. Never invoke a radio button,
    // query an exception label or return device names or sites to the panel.
    static string DeviceSample(string key, out AutomationElement selected)
    {
        selected = null;
        Check();
        Require(!edge && Windows(true).Count == 0);
        var doc = VisibleDocument();
        Require(doc != null && DocumentAddress(doc) == Address(key) &&
                doc.Current.Name == "Settings - " + Sections()[key].name);
        var main = Children(doc).Single(n => UsableGroup(n) && n.Current.AutomationId == "main");
        string positiveLabel, block, positive = "ask";
        switch (key) {
            case "jsprefs":
                positive = "allow";
                positiveLabel = "Sites can use JavaScript";
                block = "Don't allow sites to use JavaScript";
                break;
            case "imageprefs":
                positive = "allow";
                positiveLabel = "Sites can show images";
                block = "Don't allow sites to show images";
                break;
            case "popupprefs":
                positive = "allow";
                positiveLabel = "Sites can send pop-ups and use redirects";
                block = "Don't allow sites to send pop-ups or use redirects";
                break;
            case "locationprefs":
                positiveLabel = "Sites can ask for your location";
                block = "Don't allow sites to see your location";
                break;
            case "notificationprefs":
                positiveLabel = "Sites can ask to send notifications";
                block = "Don't allow sites to send notifications";
                break;
            case "micprefs": case "cameraprefs":
                var device = key == "micprefs" ? "microphone" : "camera";
                positiveLabel = "Sites can ask to use your " + device;
                block = "Don't allow sites to use your " + device;
                break;
            default: throw new InvalidOperationException();
        }
        string answer = null;
        var groups = Children(main).Where(UsableGroup).ToArray();
        Require(groups.Length <= 16);
        foreach (var group in groups) {
            var rows = Children(group);
            if (rows.Length != 2 || !rows.All(UsableGroup)) continue;
            foreach (var row in rows) {
                var radio = Children(row).SingleOrDefault(n => n.Cached.ControlType == ControlType.RadioButton);
                if (radio == null) break;
                string state = row == rows[0] ? positive : "block";
                string label = state == positive ? positiveLabel : block;
                Require(MenuControl(radio,ControlType.RadioButton,label));
                var choice = (SelectionItemPattern)radio.GetCurrentPattern(SelectionItemPattern.Pattern);
                if (choice.Current.IsSelected) {
                    Require(selected == null);
                    selected = radio;
                    answer = state;
                }
                if (row == rows[1]) {
                    Require(selected != null);
                    return answer;
                }
            }
            Require(selected == null);
        }
        throw new InvalidOperationException();
    }

    // These rows support observation only. They are deliberately separate
    // from the commands that can change Chrome appearance preferences.
    sealed class SwitchRow {
        public readonly string page, group, label;
        public SwitchRow(string page, string group, string label) {
            this.page = page; this.group = group; this.label = label;
        }
    }

    static readonly Dictionary<string, SwitchRow> SwitchRows = new Dictionary<string, SwitchRow> {
        {"readmemory", new SwitchRow("performance","toggleButton","Memory Saver")},
        {"readenergy", new SwitchRow("performance","toggleButton","Energy Saver")},
        {"readalerts", new SwitchRow("performance","performanceInterventionToggleButton","Performance issue alerts")},
        {"readinactive", new SwitchRow("performance","discardRingTreatmentToggleButton","Inactive tabs appearance")},
        {"readgraphics", new SwitchRow("system","hardwareAcceleration","Use graphics acceleration when available")},
        {"readbackground", new SwitchRow("system","","Continue running background apps when Google Chrome is closed")},
        {"readtips", new SwitchRow("system","featureNotificationsEnabled","Show system notifications about Chrome features and tips")},
        {"readprompt", new SwitchRow("downloadprefs","","Ask where to save each file before downloading")},
        {"readdownloads", new SwitchRow("downloadprefs","showDownloadsToggle","Show downloads when they're done")},
        {"readhome", new SwitchRow("appearance","","Show home button")},
        {"readtabsearch", new SwitchRow("appearance","showTabSearchButton","Show tab search button")},
        {"readgroups", new SwitchRow("appearance","showSavedTabGroups","Show tab groups in bookmarks bar")},
        {"readrecent", new SwitchRow("appearance","ctrlTabMru","Switch between two most recently used tabs with Ctrl+Tab")}
    };

    static string SwitchSnapshot(string page, string[] keys, out string identity, bool point)
    {
        identity = null;
        Check();
        Require(!edge && Windows(true).Count == 0);
        var doc = VisibleDocument(internalCheck: true);
        Require(doc != null && DocumentAddress(doc) == Address(page) &&
                doc.Current.Name == "Settings - " + Sections()[page].name);
        var main = Children(doc).SingleOrDefault(n => UsableGroup(n) && n.Current.AutomationId == "main");
        if (main == null) return null;
        var groups = Children(main);
        Require(groups.Length <= 80);
        var ids = new List<string> { String.Join(",",doc.GetRuntimeId()), String.Join(",",main.GetRuntimeId()) };
        var answers = new List<string>();
        foreach (string key in keys) {
            Check();
            var row = SwitchRows[key];
            Require(row.page == page);
            // Memory Saver and Energy Saver share a group ID. Require a
            // unique exact label in the right row and a real UIA toggle.
            var node = groups.Where(g => UsableGroup(g) && g.Current.AutomationId == row.group)
                .SelectMany(Children).SingleOrDefault(n => n.Cached.ControlType == ControlType.Button &&
                    MenuControl(n,ControlType.Button,row.label) && n.Current.AutomationId == "control");
            if (node == null) return null;
            var toggle = (TogglePattern)node.GetCurrentPattern(TogglePattern.Pattern);
            var value = toggle.Current.ToggleState;
            Require(value == ToggleState.On || value == ToggleState.Off);
            ids.Add(String.Join(",",node.GetRuntimeId()));
            answers.Add(key + (value == ToggleState.On ? " on" : " off"));
            if (point && answers.Count == keys.Length) {
                Check();
                PointAt(node, keys.Length == 2 ? "Checking both switches" :
                              row.label.Length <= 32 ? row.label : "Checking switch");
            }
        }
        identity = String.Join("|",ids);
        return String.Join(" ",answers);
    }

    static string SwitchValues(string page, string request)
    {
        var keys = request.Split(' ');
        Require(keys.Length >= 1 && keys.Length <= 2 && keys.Distinct().Count() == keys.Length &&
                keys.All(k => SwitchRows.ContainsKey(k) && SwitchRows[k].page == page));
        // A compact window closes its sidebar after the page title changes.
        // Wait only for the first observation. Never repeat an action or
        // accept a value that changed after it was first observed.
        string first, second, values;
        long until = timer.ElapsedMilliseconds + 1100;
        while ((values = SwitchSnapshot(page,keys,out first,true)) == null)
            Require(timer.ElapsedMilliseconds < until && !cancel.WaitOne(45));
        Require(!cancel.WaitOne(55));
        Require(SwitchSnapshot(page,keys,out second,false) == values && first == second && AtPage(page));
        Check();
        return values;
    }

    static string DeviceDefault(string key)
    {
        AutomationElement before, after;
        string value = DeviceSample(key,out before);
        Require(!cancel.WaitOne(55));
        Require(DeviceSample(key,out after) == value && Automation.Compare(before,after) && AtPage(key));
        Check();
        return value;
    }

    static string OpenSubpage(string destination, string origin, Section section)
    {
        Require(!edge && origin != null);
        string parent = destination == "engines" ? "search" : destination == "fonts" ? "appearance" :
            destination == "siteprefs" ? "privacy" : "siteprefs";
        string backFrom = null;
        if (destination == "siteprefs" && origin != "settings" && Sections()[origin].path.StartsWith("content/", StringComparison.Ordinal)) {
            parent = origin;
            backFrom = Sections()[origin].name;
        }
        if (origin != parent) {
            string result = OpenSection(parent,origin);
            if (result != "opened" && result != "present") return result;
        }
        stage = "section";
        bool canScroll = destination == "fonts" || destination == "jsprefs" || destination == "imageprefs" || destination == "popupprefs";
        long until = timer.ElapsedMilliseconds + 1800;
        do {
            Check();
            var doc = VisibleDocument();
            if (doc == null || Windows(true).Count != 0 || DocumentAddress(doc) != Address(parent))
                return "changed";
            var link = SettingsLink(doc,section,backFrom,canScroll);
            if (link == null) { Thread.Sleep(40); continue; }
            if (canScroll && link.Cached.IsOffscreen) {
                canScroll = false;
                var scroll = (ScrollItemPattern)link.GetCurrentPattern(ScrollItemPattern.Pattern);
                Require(doc.Current.Name == "Settings - " + Sections()[parent].name &&
                        DocumentAddress(doc) == Address(parent) && Windows(true).Count == 0);
                Check();
                scroll.ScrollIntoView();
                continue;
            }
            PointAt(link,section.name);
            stage = "changed";
            var fresh = VisibleDocument();
            Require(fresh != null && Automation.Compare(fresh,doc) && DocumentAddress(fresh) == Address(parent)
                    && fresh.Current.Name == "Settings - " + Sections()[parent].name);
            var confirmed = SettingsLink(fresh,section,backFrom);
            Require(confirmed != null && Automation.Compare(confirmed,link));
            var invoke = (InvokePattern)confirmed.GetCurrentPattern(InvokePattern.Pattern);
            Require(Windows(true).Count == 0 && DocumentAddress(fresh) == Address(parent));
            Check();
            stage = "verify";
            invoke.Invoke();
            return DestinationWait.Confirm(cancel, 2200, Check, () => AtPage(destination)) ? "opened" : "verify";
        } while (timer.ElapsedMilliseconds < until);
        return "section";
    }

    static string OpenSection(string destination, string origin)
    {
        var section = Sections()[destination];
        if (section.row != null && destination != origin) return OpenSubpage(destination,origin,section);
        stage = "section";
        var until = timer.ElapsedMilliseconds + 2600;
        bool expanded = false;
        do {
            Check();
            if (Windows(true).Count != 0) { Thread.Sleep(35); continue; }
            var doc = VisibleDocument();
            if (doc == null) { Thread.Sleep(30); continue; }
            if (origin == null || CurrentSettings(doc) != origin) return "changed";
            if (origin == destination) return AtPage(destination) ? "present" : "verify";
            bool opener;
            var item = PanelControl(doc, section, expanded, out opener);
            if (item != null && !opener) {
                Follow(doc, origin, item, section, false);
                stage = "verify";
                return DestinationWait.Confirm(cancel, 2800, Check, () => AtPage(destination)) ? "opened" : "verify";
            }
            if (!expanded && opener && item != null) {
                Follow(doc, origin, item, section, true);
                expanded = true;
            }
            Thread.Sleep(40);
        } while (timer.ElapsedMilliseconds < until);
        return "section";
    }
}
