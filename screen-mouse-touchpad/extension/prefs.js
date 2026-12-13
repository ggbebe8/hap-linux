import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';
import {buildPreferences} from './prefs-ui.js';

export default class ScreenTouchpadPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        window.set_default_size(560, 440);
        buildPreferences(window, this.getSettings());
    }
}
