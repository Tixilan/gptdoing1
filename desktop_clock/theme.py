"""Quiet silver/lavender styling grounded in the supplied illustration."""


def stylesheet(dark=False):
    base, surface, text, muted, border, selected = (
        ('#1E2232', '#292E43', '#F5F4FA', '#BDB6D4', '#424760', '#484166') if dark else
        ('#F5F4FA', '#FFFFFF', '#25283A', '#686278', '#DFDBEB', '#E8E2F3')
    )
    return f'''
    QWidget {{ color: {text}; font-family: "Microsoft YaHei UI"; font-size: 14px; }}
    QMainWindow, QDialog, QWidget#root {{ background: {base}; }}
    QFrame#sidebar {{ background: {surface}; border-right: 1px solid {border}; }}
    QFrame#mascotPanel {{ background: {selected}; border-radius: 20px; }}
    QLabel#brand {{ font-size: 22px; font-weight: 600; color: {text}; }}
    QLabel#subtle {{ color: {muted}; }}
    QLabel#heading {{ font-size: 28px; font-weight: 600; }}
    QLabel#clock {{ font-family: "Consolas"; font-size: 56px; font-weight: 400; color: {text}; }}
    QLabel#mascotName {{ font-size: 20px; font-weight: 600; }}
    QLabel#bubble {{ background: {surface}; padding: 14px; border-radius: 12px; }}
    QLabel#notice {{ background: {selected}; color: {text}; padding: 10px; border-radius: 8px; }}
    QPushButton {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; padding: 9px 15px; min-height: 20px; }}
    QPushButton:hover {{ background: {selected}; border-color: #7966A8; }}
    QPushButton:checked, QPushButton#primary {{ background: #65518E; color: #FFFFFF; border-color: #65518E; }}
    QPushButton:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QTableWidget:focus {{ border: 2px solid #9279C4; }}
    QPushButton:disabled {{ color: {muted}; }}
    QLineEdit, QSpinBox, QDateEdit, QTimeEdit, QComboBox {{ background: {surface}; border: 1px solid {border}; border-radius: 6px; padding: 7px; min-height: 22px; }}
    QComboBox QAbstractItemView {{ background: {surface}; selection-background-color: {selected}; }}
    QTableWidget, QListWidget {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; gridline-color: {border}; selection-background-color: {selected}; selection-color: {text}; }}
    QHeaderView::section {{ background: {selected}; border: none; padding: 10px; font-weight: 600; }}
    QTableWidget::item {{ padding: 8px; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: {base}; }}
    QCheckBox {{ spacing: 10px; padding: 6px 0; }}
    QMenu {{ background: {surface}; border: 1px solid {border}; padding: 4px; }}
    QMenu::item {{ padding: 8px 20px; }}
    QMenu::item:selected {{ background: {selected}; }}
    QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border}; }}
    '''
