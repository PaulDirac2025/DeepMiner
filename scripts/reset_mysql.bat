@echo off
set "PROJECT_ROOT=%~dp0.."
set "MYSQL_BIN=C:\Program Files\MySQL\MySQL Server 8.0\bin"
set "MY_INI=C:\ProgramData\MySQL\MySQL Server 8.0\my.ini"
set "RESET_SQL=%PROJECT_ROOT%\artifacts\reset_pwd.sql"

echo Stopping MySQL80...
net stop MySQL80
timeout /t 3 /nobreak >nul

echo Starting mysqld with init-file...
"%MYSQL_BIN%\mysqld.exe" --defaults-file="%MY_INI%" --init-file="%RESET_SQL%" --console
echo.
echo mysqld exited. Starting MySQL80 service...
net start MySQL80
echo Done.