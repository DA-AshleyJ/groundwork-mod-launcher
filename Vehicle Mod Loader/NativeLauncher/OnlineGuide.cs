using System;
using System.Drawing;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GroundworkLauncher {
    internal sealed partial class Launcher {
        // Co-op starts with a choice of role. The existing launch review computes
        // the prepared build's setup code before either player enters Groundwork.
        async Task OpenOnlineGuide() {
            if (busy || worksites == null) return;
            if (worksites[selectedWorksiteIndex].Kind == WorksiteKind.Legacy) {
                footer.Text = L.T("Online co-op is unavailable for legacy maps.");
                return;
            }
            bool joining = false;
            string enteredCode = "";
            using (var dialog = new Form {
                Text = L.T("Online co-op"),
                StartPosition = FormStartPosition.CenterParent,
                BackColor = BaseColor, ForeColor = Ink,
                Font = new Font("Segoe UI", 10.5f),
                ClientSize = new Size(720, 560),
                MinimumSize = new Size(660, 548),
                FormBorderStyle = FormBorderStyle.FixedDialog,
                MaximizeBox = false, MinimizeBox = false,
                Padding = new Padding(24)
            }) {
                var body = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Absolute,
                    SizeType.Absolute, SizeType.Percent, SizeType.Absolute);
                body.RowStyles[0].Height = 43;
                body.RowStyles[1].Height = 73;
                body.RowStyles[2].Height = 180;
                body.RowStyles[3].Height = 9;
                body.RowStyles[5].Height = 54;
                dialog.Controls.Add(body);

                body.Controls.Add(TextLabel(L.T("Play together"), 21, Ink, FontStyle.Bold), 0, 0);
                var introduction = TextLabel(
                    L.T("Co-op has not been verified with two players. Choose Host or Join, then compare setup codes. ") +
                    L.T("Groundwork gives the host a separate lobby code for connecting."), 10.5f, Fade);
                introduction.Dock = DockStyle.Fill;
                introduction.AutoSize = false;
                body.Controls.Add(introduction, 0, 1);

                var choices = Across(-50, -50);
                body.Controls.Add(choices, 0, 2);
                var hostCard = Stack(SizeType.Absolute, SizeType.Percent);
                var joinCard = Stack(SizeType.Absolute, SizeType.Percent);
                Card(hostCard); Card(joinCard);
                hostCard.Margin = new Padding(0, 0, 9, 0);
                joinCard.Margin = new Padding(9, 0, 0, 0);
                hostCard.RowStyles[0].Height = joinCard.RowStyles[0].Height = 48;
                choices.Controls.Add(hostCard, 0, 0);
                choices.Controls.Add(joinCard, 1, 0);
                var hostChoice = Action(L.T("Host a game"), true);
                var joinChoice = Action(L.T("Join a game"));
                foreach (var choice in new[] {hostChoice, joinChoice}) {
                    choice.Dock = DockStyle.Fill;
                    choice.AutoSize = false;
                    choice.Margin = new Padding(0, 0, 0, 9);
                }
                hostCard.Controls.Add(hostChoice, 0, 0);
                joinCard.Controls.Add(joinChoice, 0, 0);
                var hostSteps = TextLabel(
                    L.T("1  Prepare and copy your setup code.\r\n") +
                    L.T("2  In Groundwork, open Multiplayer (Beta) and choose Host Game.\r\n") +
                    L.T("3  Send your friend the lobby code shown there."), 10, Ink);
                var joinSteps = TextLabel(
                    L.T("1  Ask your host for their setup code.\r\n") +
                    L.T("2  Compare setups in the launcher.\r\n") +
                    L.T("3  In Groundwork, choose Join by Code and enter their lobby code."), 10, Ink);
                foreach (var label in new[] {hostSteps, joinSteps}) {
                    label.Dock = DockStyle.Fill;
                    label.AutoSize = false;
                    label.Margin = new Padding(0, 6, 0, 0);
                }
                hostCard.Controls.Add(hostSteps, 0, 1);
                joinCard.Controls.Add(joinSteps, 0, 1);

                var details = Stack(SizeType.Absolute, SizeType.Absolute, SizeType.Percent);
                Card(details);
                details.RowStyles[0].Height = 31;
                details.RowStyles[1].Height = 42;
                details.Margin = new Padding(0);
                body.Controls.Add(details, 0, 4);
                var detailTitle = TextLabel(L.T("Before you host"), 11, Ink, FontStyle.Bold);
                details.Controls.Add(detailTitle, 0, 0);
                var explanation = TextLabel(
                    L.T("Keep the selected map and mods as shown on Play. Your friend needs the same setup. ") +
                    L.T("The setup code checks files. The lobby code connects players in the game."), 10, Fade);
                explanation.Dock = DockStyle.Fill;
                explanation.AutoSize = false;
                details.Controls.Add(explanation, 0, 1);
                var code = new TextBox {
                    AccessibleName = L.T("Host setup code"),
                    BorderStyle = BorderStyle.None,
                    BackColor = InputColor, ForeColor = Ink,
                    Dock = DockStyle.Fill, MaxLength = 40
                };
                var codeFrame = InputFrame(code, 39);
                codeFrame.Dock = DockStyle.Top;
                codeFrame.Visible = false;
                details.Controls.Add(codeFrame, 0, 2);

                var actions = Across(-100, 0, 0);
                actions.Controls.Add(OneLine(L.T("Both players need their own Steam account."), Fade, 9), 0, 0);
                var cancel = Action(L.T("Cancel"));
                cancel.DialogResult = DialogResult.Cancel;
                var continueButton = Action(L.T("Continue to host"), true);
                continueButton.DialogResult = DialogResult.OK;
                actions.Controls.Add(cancel, 1, 0);
                actions.Controls.Add(continueButton, 2, 0);
                cancel.Anchor = continueButton.Anchor = AnchorStyles.Right;
                cancel.Margin = continueButton.Margin = new Padding(8, 5, 0, 0);
                body.Controls.Add(actions, 0, 5);
                dialog.AcceptButton = continueButton;
                dialog.CancelButton = cancel;

                Action update = delegate {
                    hostChoice.BackColor = joining ? Line : Gold;
                    hostChoice.ForeColor = joining ? Ink : BaseColor;
                    joinChoice.BackColor = joining ? Gold : Line;
                    joinChoice.ForeColor = joining ? BaseColor : Ink;
                    detailTitle.Text = joining ? L.T("Host setup code") : L.T("Before you host");
                    explanation.Text = joining
                        ? L.T("Paste the code from the host's launcher. The next screen compares it with your prepared files.")
                        : L.T("Keep the selected map and mods as shown on Play. Your friend needs the same setup. ") +
                          L.T("The setup code checks files. The lobby code connects players in the game.");
                    codeFrame.Visible = joining;
                    continueButton.Text = joining ? L.T("Continue to join") : L.T("Continue to host");
                    dialog.ActiveControl = joining ? (Control)code : continueButton;
                };
                hostChoice.Click += delegate { joining = false; update(); };
                joinChoice.Click += delegate { joining = true; update(); };
                update();
                if (dialog.ShowDialog(this) != DialogResult.OK) return;
                enteredCode = code.Text.Trim();
            }
            await Launch(true, joining ? enteredCode : null);
        }
    }
}
