// The explorer's editor panel: CodeMirror 6 with Python, exposed as window.RacePlanEditor.create().
import {EditorState} from '@codemirror/state';
import {
  EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection,
  highlightSpecialChars, dropCursor, rectangularSelection, crosshairCursor
} from '@codemirror/view';
import {defaultKeymap, history, historyKeymap, indentWithTab} from '@codemirror/commands';
import {
  indentOnInput, bracketMatching, foldGutter, foldKeymap, syntaxHighlighting, defaultHighlightStyle, indentUnit
} from '@codemirror/language';
import {searchKeymap, highlightSelectionMatches} from '@codemirror/search';
import {closeBrackets, closeBracketsKeymap} from '@codemirror/autocomplete';
import {python} from '@codemirror/lang-python';

function create(parent, {doc = '', onChange = () => {}, onSave = () => {}} = {}) {
  let view;
  const state = () => EditorState.create({
    doc,
    extensions: [
      lineNumbers(), highlightActiveLineGutter(), foldGutter(), highlightSpecialChars(), history(), drawSelection(),
      dropCursor(), EditorState.allowMultipleSelections.of(true), indentOnInput(), indentUnit.of('    '),
      EditorState.tabSize.of(4), syntaxHighlighting(defaultHighlightStyle, {fallback: true}), bracketMatching(),
      closeBrackets(), rectangularSelection(), crosshairCursor(), highlightActiveLine(), highlightSelectionMatches(),
      python(),
      keymap.of([
        {key: 'Mod-s', preventDefault: true, run: () => { onSave(); return true; }},
        ...closeBracketsKeymap, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...foldKeymap, indentWithTab
      ]),
      EditorView.updateListener.of(update => { if (update.docChanged) onChange(); }),
      EditorView.theme({'&': {height: '100%', fontSize: '13px'}, '.cm-scroller': {fontFamily: 'Consolas, Menlo, monospace'}})
    ]
  });
  view = new EditorView({state: state(), parent});
  return {
    getText: () => view.state.doc.toString(),
    // A new document also starts a new undo history: undo never crosses into another file's text.
    setText(text) { doc = text; view.setState(state()); },
    gotoLine(number) {
      const line = view.state.doc.line(Math.min(Math.max(1, number), view.state.doc.lines));
      view.dispatch({selection: {anchor: line.from, head: line.to}, scrollIntoView: true});
      view.focus();
    },
    focus: () => view.focus(),
    destroy: () => view.destroy()
  };
}

window.RacePlanEditor = {create};
