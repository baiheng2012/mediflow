package com.mediflow.appointment.service;

import com.mediflow.appointment.entity.Appointment;
import com.mediflow.appointment.entity.AppointmentStatus;
import com.mediflow.appointment.entity.Schedule;
import com.mediflow.appointment.exception.BizException;
import com.mediflow.appointment.repository.AppointmentRepository;
import com.mediflow.appointment.repository.ScheduleRepository;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import io.micrometer.core.instrument.MeterRegistry;

import java.util.List;

/**
 * 预约核心服务。
 * 为什么用 TransactionTemplate 而不是 @Transactional？
 *   因为我们需要"事务失败后再去回滚 Redis"。如果整个 book() 方法加 @Transactional，
 *   异常时事务回滚发生在方法之外，我们没法在回滚后做补偿；
 *   用 TransactionTemplate 可以精确控制事务边界，在事务外 catch 异常并补偿。
 */
@Service
public class AppointmentService {

    private final ScheduleRepository scheduleRepo;
    private final AppointmentRepository appointmentRepo;
    private final StockService stockService;
    private final TransactionTemplate tx;
    private final MeterRegistry metrics;

    public AppointmentService(ScheduleRepository scheduleRepo,
                              AppointmentRepository appointmentRepo,
                              StockService stockService,
                              PlatformTransactionManager txManager,
                              MeterRegistry metrics) {
        this.scheduleRepo = scheduleRepo;
        this.appointmentRepo = appointmentRepo;
        this.stockService = stockService;
        this.tx = new TransactionTemplate(txManager);
        this.metrics = metrics;    
    }

    /**
     * 预约挂号。
     * 流程：校验号源存在 → Redis 原子扣减 → 数据库事务落库 → 失败则补偿 Redis。
     */
    public Appointment book(Long scheduleId, Long patientId) {
        Schedule schedule = scheduleRepo.findById(scheduleId)
                .orElseThrow(() -> new BizException(HttpStatus.NOT_FOUND, "号源不存在"));

        // ① Redis 原子扣减
        long r = stockService.reserve(scheduleId, patientId);
        if (r == StockService.NOT_INIT) {
            // Redis 里没有这个号源的数据（例如 Redis 重启过），从数据库预热后重试一次
            warmUp(schedule);
            r = stockService.reserve(scheduleId, patientId);
        }
        if (r == StockService.ALREADY_BOOKED) {
            throw new BizException(HttpStatus.CONFLICT, "您已预约过该号源");
        }
        if (r != StockService.OK) {   // SOLD_OUT 或预热后仍异常
            throw new BizException(HttpStatus.CONFLICT, "号源已满");
        }

        // ② 数据库事务落库；任何异常都要补偿 Redis，否则会"少卖"（Redis 扣了但数据库没记录）
        //try {
        //    return tx.execute(status -> persistBooking(scheduleId, patientId));
        //} catch (RuntimeException e) {
        //    stockService.release(scheduleId, patientId);
        //    throw e;
        //}

        if (r == StockService.ALREADY_BOOKED) {
            metrics.counter("mediflow_booking_total", "result", "duplicate").increment();
            throw new BizException(HttpStatus.CONFLICT, "您已预约过该号源");
        }
        if (r != StockService.OK) {
            metrics.counter("mediflow_booking_total", "result", "sold_out").increment();
            throw new BizException(HttpStatus.CONFLICT, "号源已满");
        }
        try {
            Appointment saved = tx.execute(status -> persistBooking(scheduleId, patientId));
            metrics.counter("mediflow_booking_total", "result", "success").increment();
            return saved;
        } catch (RuntimeException e) {
            metrics.counter("mediflow_booking_total", "result", "db_rollback").increment();
            stockService.release(scheduleId, patientId);
            throw e;
        }


    }

    /** 数据库事务体：扣减库存 + 写预约记录（在 TransactionTemplate 中执行） */
    private Appointment persistBooking(Long scheduleId, Long patientId) {
        // 条件更新：remaining>0 才扣，返回 0 说明数据库侧已无号
        if (scheduleRepo.decrementQuota(scheduleId) == 0) {
            throw new BizException(HttpStatus.CONFLICT, "号源已满");
        }
        // 取消过的预约复用同一行；没有则新建
        Appointment a = appointmentRepo.findByScheduleIdAndPatientId(scheduleId, patientId)
                .orElseGet(Appointment::new);
        if (a.getId() != null && a.getStatus() == AppointmentStatus.BOOKED) {
            throw new BizException(HttpStatus.CONFLICT, "您已预约过该号源");
        }
        a.setScheduleId(scheduleId);
        a.setPatientId(patientId);
        a.setStatus(AppointmentStatus.BOOKED);
        return appointmentRepo.save(a);
    }

  
    /** 取消预约：先校验这条预约属于当前用户；数据库先改状态并归还号，提交成功后再释放 Redis */
    public Appointment cancel(Long appointmentId, Long userId) {
        Appointment a = tx.execute(status -> {
            Appointment found = appointmentRepo.findById(appointmentId)
                    .orElseThrow(() -> new BizException(HttpStatus.NOT_FOUND, "预约不存在"));
            // 越权检查：只能取消自己的预约
            if (!found.getPatientId().equals(userId)) {
                throw new BizException(HttpStatus.FORBIDDEN, "无权取消他人的预约");
            }
            if (found.getStatus() == AppointmentStatus.CANCELLED) {
                return found;   // 幂等：重复取消不报错
            }
            found.setStatus(AppointmentStatus.CANCELLED);
            appointmentRepo.save(found);
            scheduleRepo.incrementQuota(found.getScheduleId());
            return found;
        });
        stockService.release(a.getScheduleId(), a.getPatientId());
        return a;
    }



    /** 查询某患者的所有预约 */
    public List<Appointment> listByPatient(Long patientId) {
        return appointmentRepo.findByPatientIdOrderByCreatedAtDesc(patientId);
    }

    /** 从数据库把某号源的库存和已预约名单加载进 Redis */
    private void warmUp(Schedule schedule) {
        List<Long> bookedIds = appointmentRepo
                .findByScheduleIdAndStatus(schedule.getId(), AppointmentStatus.BOOKED)
                .stream().map(Appointment::getPatientId).toList();
        stockService.init(schedule.getId(), schedule.getRemainingQuota(), bookedIds);
    }
}