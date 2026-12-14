# Connecting to the Raspberry Pi

## 1. Check that the Raspberry Pi is reachable

Open **PowerShell** or another terminal on your laptop.

Run:

```bash
ping pouringFYP.local
```

If the Raspberry Pi is connected correctly, you should receive replies from the device.

Example:

```text
Reply from ...
```

---

## 2. Connect to the Raspberry Pi using SSH

Run:

```bash
ssh pour@pouringFYP.local
```

The first time you connect, you may see:

```text
Are you sure you want to continue connecting (yes/no/[fingerprint])?
```

Type:

```text
yes
```

Then enter the Raspberry Pi password:

```text
password
```

> Note: when typing the password in the terminal, nothing will appear on the screen. This is normal.

If the connection is successful, you should see something similar to:

```text
pour@pouringFYP:~ $
```

This means you are now connected to the Raspberry Pi.

---

# Connecting VS Code to the Raspberry Pi Using SSH

## 3. Install the Remote - SSH Extension

1. Open **Visual Studio Code**.
2. Click the **Extensions** icon on the left side.
3. Search for:

```text
Remote - SSH
```

4. Install the extension made by **Microsoft**.

---

## 4. Open the Remote SSH Command

Press:

```text
Ctrl + Shift + P
```

Search for:

```text
Remote-SSH: Connect to Host
```

If no SSH host has been configured yet, choose:

```text
+ Add New SSH Host...
```

---

## 5. Add the Raspberry Pi SSH Connection

Enter:

```bash
ssh pour@pouringFYP.local
```

Then press **Enter**.

---

## 6. Choose the SSH Configuration File

VS Code will ask where to save the SSH connection.

Choose:

```text
C:\Users\User\.ssh\config
```

This saves the Raspberry Pi as a known SSH host for VS Code.

---

## 7. Connect to the Raspberry Pi

Press:

```text
Ctrl + Shift + P
```

Search again for:

```text
Remote-SSH: Connect to Host
```

Then select:

```text
pouringFYP.local
```

---

## 8. Select the Remote Operating System

VS Code will ask:

```text
Select the platform of the remote host "pouringFYP.local"
```

Choose:

```text
Linux
```

The Raspberry Pi uses Linux.

---

## 9. Enter the Raspberry Pi Password

When prompted, enter:

```text
password
```

VS Code will then install and configure the **VS Code Server** on the Raspberry Pi.

This may take a short time the first time you connect.

---

## 10. Confirm the Connection

Once connected, check the bottom-left corner of VS Code.

You should see something similar to:

```text
SSH: pouringFYP.local
```

This means VS Code is now connected to the Raspberry Pi.

You can now:

- Edit files stored on the Raspberry Pi
- Open folders on the Raspberry Pi
- Run Python code on the Raspberry Pi
- Use the Raspberry Pi terminal
- Install extensions for the Raspberry Pi environment

---

# Raspberry Pi Connection Details

**Hostname:**

```text
pouringFYP
```

**Username:**

```text
pour
```

**Password:**

```text
password
```

**SSH command:**

```bash
ssh pour@pouringFYP.local
```

---

# Opening a Project Folder on the Raspberry Pi

After connecting through VS Code Remote SSH:

1. Click **File**.
2. Select **Open Folder**.
3. Open the home directory:

```text
/home/pour
```

You can create a project folder for the FYP, for example:

```text
/home/pour/FYP
```

If the folder does not exist yet, open the VS Code terminal and run:

```bash
mkdir -p ~/FYP
cd ~/FYP
```

The project folder will now be:

```text
/home/pour/FYP
```

You can use this folder to store the Raspberry Pi code for the pouring system.

---

# Using the VS Code Terminal

While connected to the Raspberry Pi through Remote SSH, open the VS Code terminal using:

```text
Ctrl + `
```

or go to:

```text
Terminal → New Terminal
```

The terminal should show something similar to:

```text
pour@pouringFYP:~ $
```

This means the terminal commands are being executed directly on the Raspberry Pi.

You can check the current user with:

```bash
whoami
```

Expected result:

```text
pour
```

You can check the Raspberry Pi hostname with:

```bash
hostname
```

Expected result:

```text
pouringFYP
```

---

# Disconnecting From the Raspberry Pi

## From PowerShell

If you connected using:

```bash
ssh pour@pouringFYP.local
```

type:

```bash
exit
```

This will return you to your Windows PowerShell terminal.

---

## From VS Code

Click the Remote SSH connection indicator in the bottom-left corner of VS Code.

Then choose:

```text
Close Remote Connection
```

This disconnects VS Code from the Raspberry Pi.





### ssh to the pi
```bash
ssh -6 pour@fe80::ba27:ebff:fecf:a4e7%24
```





## From pronterface
1. Connect the printer to the respective port
2. try to move xyz axis. 
3. 
```bash
M302 P1     # Allow the motor to move without heating the nozzle.
M83         # Set the extruder to relative movement mode.
G1 E1 F30   # Move the extruder motor. (G1: linear movement, E1: move 1mm of filament, F30: speed of 30mm/min)
```
example:
| Command | Action |
| :--- | :--- |
| `G1 E5 F60` | Move forward 5 mm at 1 mm/s |
| `G1 E10 F120` | Move forward 10 mm at 2 mm/s |
| `G1 E-5 F60` | Move backward 5 mm at 1 mm/s |
| `G1 E20 F300` | Move forward 20 mm at 5 mm/s |