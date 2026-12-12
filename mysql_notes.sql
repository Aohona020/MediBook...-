-- MySQL version e stored procedure (viva te dekhanor jonno; project e SQLite use hoyeche)
-- MySQL e schema.sql er AUTOINCREMENT -> AUTO_INCREMENT, TEXT date -> DATE/TIME, datetime('now') -> NOW() hobe.
-- MySQL e partial index nai, tai: UNIQUE(doctor_id, appointment_date, start_time) rakhte hoy
-- ar cancelled hole row delete/alada table e move kora hoy.

DELIMITER //
CREATE PROCEDURE book_appointment(
  IN p_patient INT, IN p_doctor INT, IN p_date DATE, IN p_time TIME,
  IN p_reason VARCHAR(255), IN p_method VARCHAR(10), OUT p_result VARCHAR(50))
BEGIN
  DECLARE v_fee DECIMAL(10,2);
  DECLARE v_aid INT;
  IF EXISTS (SELECT 1 FROM appointments
             WHERE doctor_id=p_doctor AND appointment_date=p_date
               AND start_time=p_time AND status<>'cancelled') THEN
    SET p_result = 'SLOT_TAKEN';
  ELSE
    SELECT fee INTO v_fee FROM doctors WHERE doctor_id=p_doctor;
    START TRANSACTION;
    INSERT INTO appointments(patient_id,doctor_id,appointment_date,start_time,status,reason)
      VALUES(p_patient,p_doctor,p_date,p_time,'confirmed',p_reason);
    SET v_aid = LAST_INSERT_ID();
    INSERT INTO payments(appointment_id,amount,method,status)
      VALUES(v_aid,v_fee,p_method,'pending');
    COMMIT;
    SET p_result = 'BOOKED';
  END IF;
END //
DELIMITER ;

-- Use: CALL book_appointment(1,1,'2026-12-14','10:00:00','checkup','Cash',@r); SELECT @r;
