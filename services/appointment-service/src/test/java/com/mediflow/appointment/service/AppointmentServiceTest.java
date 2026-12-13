package com.mediflow.appointment.service;

import com.mediflow.appointment.entity.Appointment;
import com.mediflow.appointment.entity.AppointmentStatus;
import com.mediflow.appointment.entity.Schedule;
import com.mediflow.appointment.exception.BizException;
import com.mediflow.appointment.repository.AppointmentRepository;
import com.mediflow.appointment.repository.ScheduleRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.transaction.PlatformTransactionManager;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyCollection;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;

/**
 * 预约核心流程单元测试。Redis 层（StockService）、数据库层（Repository）、事务管理器都用替身，
 * 重点验证"编排逻辑"：各种 Redis 返回码的处理、数据库失败时是否补偿回滚 Redis、越权取消。
 * （真正的并发防超卖由前面的 200 并发压测验证，不在单元测试范围。）
 */
class AppointmentServiceTest {

    private final ScheduleRepository scheduleRepo = mock(ScheduleRepository.class);
    private final AppointmentRepository appointmentRepo = mock(AppointmentRepository.class);
    private final StockService stock = mock(StockService.class);
    private final PlatformTransactionManager txManager = mock(PlatformTransactionManager.class);
    private final AppointmentService service =
            new AppointmentService(scheduleRepo, appointmentRepo, stock, txManager, new SimpleMeterRegistry());

    @BeforeEach
    void setUp() {
        Schedule s = new Schedule();
        s.setId(1L);
        s.setRemainingQuota(5);
        when(scheduleRepo.findById(1L)).thenReturn(Optional.of(s));
        when(appointmentRepo.save(any(Appointment.class))).thenAnswer(inv -> inv.getArgument(0));
    }

    @Test
    void unknownScheduleReturns404() {
        when(scheduleRepo.findById(99L)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.book(99L, 10L))
                .isInstanceOfSatisfying(BizException.class,
                        e -> assertThat(e.getStatus()).isEqualTo(HttpStatus.NOT_FOUND));
    }

    @Test
    void soldOutInRedisIsRejectedWithoutTouchingDatabase() {
        when(stock.reserve(1L, 10L)).thenReturn(StockService.SOLD_OUT);
        assertThatThrownBy(() -> service.book(1L, 10L))
                .isInstanceOfSatisfying(BizException.class,
                        e -> assertThat(e.getStatus()).isEqualTo(HttpStatus.CONFLICT));
        verify(scheduleRepo, never()).decrementQuota(any());   // 被 Redis 挡住，数据库零压力
        verify(stock, never()).release(any(), any());          // 没扣过，也就不用补偿
    }

    @Test
    void duplicateBookingIsRejected() {
        when(stock.reserve(1L, 10L)).thenReturn(StockService.ALREADY_BOOKED);
        assertThatThrownBy(() -> service.book(1L, 10L))
                .isInstanceOf(BizException.class).hasMessage("您已预约过该号源");
    }

    @Test
    void successfulBookingPersistsBookedAppointment() {
        when(stock.reserve(1L, 10L)).thenReturn(StockService.OK);
        when(scheduleRepo.decrementQuota(1L)).thenReturn(1);
        when(appointmentRepo.findByScheduleIdAndPatientId(1L, 10L)).thenReturn(Optional.empty());

        Appointment a = service.book(1L, 10L);

        assertThat(a.getStatus()).isEqualTo(AppointmentStatus.BOOKED);
        assertThat(a.getPatientId()).isEqualTo(10L);
        verify(stock, never()).release(any(), any());
    }

    @Test
    void redisNotInitializedTriggersWarmUpThenRetry() {
        when(stock.reserve(1L, 10L)).thenReturn(StockService.NOT_INIT, StockService.OK);
        when(appointmentRepo.findByScheduleIdAndStatus(1L, AppointmentStatus.BOOKED)).thenReturn(List.of());
        when(scheduleRepo.decrementQuota(1L)).thenReturn(1);
        when(appointmentRepo.findByScheduleIdAndPatientId(1L, 10L)).thenReturn(Optional.empty());

        Appointment a = service.book(1L, 10L);

        verify(stock).init(eq(1L), eq(5), anyCollection());    // 从数据库预热了 Redis
        assertThat(a.getStatus()).isEqualTo(AppointmentStatus.BOOKED);
    }

    @Test
    void databaseFailureCompensatesRedis() {
        when(stock.reserve(1L, 10L)).thenReturn(StockService.OK);
        when(scheduleRepo.decrementQuota(1L)).thenReturn(0);   // Redis 放行了，但数据库已无号

        assertThatThrownBy(() -> service.book(1L, 10L)).isInstanceOf(BizException.class);

        verify(stock).release(1L, 10L);                        // 关键：补偿回滚，否则会"少卖"
    }

    @Test
    void cannotCancelSomeoneElsesAppointment() {
        Appointment other = new Appointment();
        other.setId(5L);
        other.setScheduleId(1L);
        other.setPatientId(10L);
        other.setStatus(AppointmentStatus.BOOKED);
        when(appointmentRepo.findById(5L)).thenReturn(Optional.of(other));

        assertThatThrownBy(() -> service.cancel(5L, 11L))
                .isInstanceOfSatisfying(BizException.class,
                        e -> assertThat(e.getStatus()).isEqualTo(HttpStatus.FORBIDDEN));
        verify(stock, never()).release(any(), any());
        assertThat(other.getStatus()).isEqualTo(AppointmentStatus.BOOKED);   // 状态没被改
    }

    @Test
    void cancelReturnsQuotaAndReleasesRedis() {
        Appointment mine = new Appointment();
        mine.setId(5L);
        mine.setScheduleId(1L);
        mine.setPatientId(10L);
        mine.setStatus(AppointmentStatus.BOOKED);
        when(appointmentRepo.findById(5L)).thenReturn(Optional.of(mine));

        Appointment a = service.cancel(5L, 10L);

        assertThat(a.getStatus()).isEqualTo(AppointmentStatus.CANCELLED);
        verify(scheduleRepo).incrementQuota(1L);
        verify(stock).release(1L, 10L);
    }
}